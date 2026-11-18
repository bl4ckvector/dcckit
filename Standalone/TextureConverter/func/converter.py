import os
import re
import shutil
import subprocess
import tempfile
import time
import OpenImageIO as oiio
from pathlib import Path
from typing import Optional


OCIO_CONFIG = r'Q:\Pipeline\OCIO\aces_1_2_vanilla\config.ocio'

# txmake -pattern selects how many filter resolutions are written to the output.
#
#   single    one level only
#   diagonal  the standard mip chain
#   all       ripmaps (every s/t resolution pair -- far larger, only useful for
#             extreme anisotropy)
#
# "single" was the historic setting and it is why published .tex maps carried
# `tiles (type tiledesc): single level`. Without a mip pyramid RenderMan reads
# full-resolution texels at every shading sample no matter how small the object
# is on screen, and PxrTexture's max-resolution controls (the Max Texture
# Resolution parms on the ZebuFX render-settings HDA) silently do nothing.
MIP_PATTERN = "diagonal"

# ...but NOT for displacement and bump.
#
# Those maps encode high-frequency geometric detail as a narrow band around a
# neutral midpoint -- measured on a production ZDISP: values span 0.4791-0.5132
# around a 0.5 midpoint, std 0.00078. Mip filtering averages neighbouring texels,
# which pulls that band straight back toward the midpoint: the same map retains
# only 73% of its deviation by mip 4 and 33% by mip 6, and a midpoint value means
# zero displacement. BUMP is worse, retaining 37% by mip 4. Broad-band maps are
# unaffected -- COL retains 96% -- which is why mipmapping every map looked fine
# until a lookdev artist noticed displacement had stopped registering.
#
# These stay single-level. They still get compression, which is where most of the
# size win came from anyway.
SINGLE_LEVEL_PATTERN = "single"
GEOMETRIC_MAP_TOKENS = frozenset({"disp", "zdisp", "bump", "height"})


def is_geometric_map(path_or_name: str) -> bool:
    """
    True for displacement/bump-style maps, which must not be mipmapped.

    Matches on underscore-delimited tokens of the filename so that the pipeline's
    {asset}_{variant}_{channel}_{udim} convention resolves cleanly and a name
    like "displayPanel" does not false-positive on "disp".
    """
    stem = os.path.splitext(os.path.basename(path_or_name))[0].lower()
    tokens = set(re.split(r"[^a-z0-9]+", stem))
    return bool(tokens & GEOMETRIC_MAP_TOKENS)


def pattern_for(path_or_name: str) -> str:
    """txmake -pattern appropriate to what this map represents."""
    return SINGLE_LEVEL_PATTERN if is_geometric_map(path_or_name) else MIP_PATTERN

# EXR-side compression accepted by txmake. OpenImageIO additionally accepts
# "zips", so the UI list is a superset -- anything txmake does not know has to be
# caught here or the whole batch fails one file at a time.
TXMAKE_COMPRESSIONS = frozenset(
    {"none", "rle", "zip", "piz", "pxr24", "b44", "b44a", "dwaa", "dwab"}
)

# "zip" is lossless and roughly offsets the ~33% a mip pyramid adds.
DEFAULT_TEX_COMPRESSION = "zip"


# --- Camera RAW (.cr2/.cr3) ------------------------------------------------
#
# OpenImageIO is not built with the LibRaw plugin here (its extension_list has no
# "raw:" entry), so a Bayer file cannot be opened as an ImageBuf at all. RAW is
# demosaiced by rawtoaces instead -- the same binary, with the same two flags,
# that Q:\METAL\softwares\Launchers\raw2exr already uses, so a .cr3 converted
# here and one converted there land on identical pixels.
#
# rawtoaces emits linear ACES2065-1 (AP0) half float with the ACES chromaticities
# and acesImageContainerFlag in the header -- NOT the "ACES - ACEScg" every
# txmake-backed conversion in this module produces. That is deliberate: AP0 is
# the ACES container standard for camera originals, and the OIIO finishing pass
# below carries the chromaticities through untouched so downstream tools can read
# what the file actually is.
RAWTOACES_DIR = r"Q:\METAL\softwares\Frameworks\rawtoaces"

# 0 = white balance from file metadata, 1 = colour matrix from file metadata.
# mat-method 1 is what keeps this working on any body: method 0 needs a spectral
# sensitivity dataset under AMPAS_DATA_PATH and only a handful of cameras ship one.
RAWTOACES_WB_METHOD = "0"
RAWTOACES_MAT_METHOD = "1"

# rawtoaces derives its own output name from the input and ignores the working
# directory -- it always writes <input dir>/<stem>_aces.exr.
RAWTOACES_SUFFIX = "_aces.exr"

RAW_EXTENSIONS = frozenset({".cr2", ".cr3"})


def _resolve_txmake() -> Optional[str]:
    """
    Resolve the full path to txmake.exe under %RMANTREE%/bin.
    Avoids depending on RMANTREE/bin being present on the system PATH.
    """
    rman_tree = os.environ.get("RMANTREE")
    if not rman_tree:
        return None
    txmake = Path(rman_tree) / "bin" / ("txmake.exe" if os.name == "nt" else "txmake")
    return str(txmake) if txmake.exists() else None


def _build_txmake_cmd(
    txmake_exe: str,
    input_path: str,
    destfile: str,
    float_flag: str,
    ocio_convert: Optional[str],
    compression: Optional[str] = None,
    channels: Optional[str] = None,
    extra_flags: str = "",
    wrap_mode: str = "periodic",
    pattern: Optional[str] = None,
    verbose: bool = False,
) -> str:
    """
    Assemble a txmake command line shared by every txmake-backed conversion.

    Args:
        float_flag:   '-half' or '-float'.
        ocio_convert: quoted '<in space> <out space>' pair, or None to omit the
                      OCIO flags entirely. None is required when the input has
                      already been through the colour transform -- re-running it
                      would apply the transform a second time.
        compression:  EXR compression name. None/empty falls back to
                      DEFAULT_TEX_COMPRESSION -- callers that leave it unset
                      must not silently produce uncompressed output.
        channels:     value for txmake's -ch, e.g. '0' to keep only the first
                      channel of a monochrome mask stored as RGB/RGBA. None
                      leaves every channel intact.
        extra_flags:  additional flags spliced in, e.g. '-envlatl'.
    """
    compression = (compression or DEFAULT_TEX_COMPRESSION).strip().lower()
    if compression not in TXMAKE_COMPRESSIONS:
        print(
            f"Warning: txmake does not accept compression '{compression}' -- "
            f"falling back to '{DEFAULT_TEX_COMPRESSION}'."
        )
        compression = DEFAULT_TEX_COMPRESSION

    parts = [
        f'"{txmake_exe}"',
        f"-mode {wrap_mode}",
        float_flag,
        f"-compression {compression}",
        "-format openexr",
        "-resize up",
        f"-pattern {pattern or pattern_for(input_path)}",
    ]
    if channels:
        parts.append(f"-ch {channels}")
    if extra_flags:
        parts.append(extra_flags)
    if ocio_convert:
        parts += [
            f'-ocioconfig "{OCIO_CONFIG}"',
            f"-ocioconvert {ocio_convert}",
        ]
    parts.append("-filter blackman-harris")
    if verbose:
        parts.append("-verbose")
    parts += [f'"{input_path}"', f'"{destfile}"']
    return " ".join(parts)


def tex_mip_levels(path: str) -> int:
    """
    Number of mip levels in a .tex/.exr. 1 means no pyramid.

    A published map reporting 1 is why RenderMan reads full-resolution texels at
    every shading sample and why PxrTexture's max-resolution controls do nothing.
    """
    inp = oiio.ImageInput.open(path)
    if inp is None:
        return 0
    try:
        levels = 0
        while inp.seek_subimage(0, levels):
            levels += 1
        return levels
    finally:
        inp.close()


def read_tex_profile(path: str) -> Optional[dict]:
    """
    Describe an existing texture well enough to rebuild it without changing
    anything but the container: pixel depth, wrap mode, channel count, mips.
    Returns None if the file cannot be opened.
    """
    inp = oiio.ImageInput.open(path)
    if inp is None:
        return None
    try:
        spec = inp.spec()
        wrap = spec.getattribute("wrapmodes") or "periodic,periodic"
        depth = str(spec.format)
        compression = str(spec.getattribute("compression") or "none").split(",")[0].strip()
        levels = 0
        while inp.seek_subimage(0, levels):
            levels += 1
    finally:
        inp.close()

    return {
        "width": spec.width,
        "height": spec.height,
        "nchannels": spec.nchannels,
        "depth": depth,
        "compression": compression,
        # txmake's -mode sets both s and t; the stored attribute is "s,t".
        "wrap_mode": str(wrap).split(",")[0].strip() or "periodic",
        "mip_levels": levels,
    }


def remaster_tex(
    input_path: str,
    output_path: str,
    compression: Optional[str] = None,
    verbose: bool = False,
) -> bool:
    """
    Rewrite an existing .tex as a mipmapped, compressed .tex without altering
    pixel values.

    This is the repair path for maps published before MIP_PATTERN was corrected.
    It deliberately passes ocio_convert=None: the source has already been through
    the OCIO transform at its original conversion, and re-applying it would
    double-transform every non-COL map. Depth and wrap mode are read back from
    the source so the only thing that changes is the container.
    """
    profile = read_tex_profile(input_path)
    if profile is None:
        print(f"Error: could not open '{input_path}' to read its profile.")
        return False

    txmake_exe = _resolve_txmake()
    if not txmake_exe:
        print("Error: txmake not found. Set RMANTREE to a valid RenderMan install.")
        return False

    float_flag = "-half" if profile["depth"] == "half" else "-float"
    cmd = _build_txmake_cmd(
        txmake_exe, input_path, output_path,
        float_flag=float_flag,
        ocio_convert=None,
        compression=compression,
        wrap_mode=profile["wrap_mode"],
        verbose=verbose,
    )
    return _run_txmake(cmd, input_path, verbose=verbose)


def _run_txmake(cmd: str, input_path: str, verbose: bool = False) -> bool:
    """Run an assembled txmake command, reporting timing and failures."""
    if verbose:
        print(f"Running: {cmd}")

    t0 = time.perf_counter()
    result = subprocess.run(cmd, shell=True, capture_output=not verbose, text=True)
    elapsed = time.perf_counter() - t0
    if result.returncode == 0:
        print(f"  [txmake] {os.path.basename(input_path)}  total={elapsed:.2f}s")
        return True

    print(f"Error: txmake failed with exit code {result.returncode} ({elapsed:.2f}s)")
    if not verbose and result.stderr:
        print(result.stderr)
    return False


def convert_image(
    input_path: str,
    output_path: Optional[str] = None,
    output_format: str = "exr",
    compression: str = "zip",
    half_precision: bool = False,
    verbose: bool = False
) -> bool:
    ext_map = {
        "exr": ".exr", "tex": ".tex", "png": ".png", "jpeg": ".jpeg",
        "jpg": ".jpg", "bmp": ".bmp", "tiff": ".tiff", "tif": ".tif"
    }
    output_format = output_format.lower()
    if output_format not in ext_map:
        print(f"Unsupported output format: {output_format}")
        return False
    if not os.path.exists(input_path):
        print(f"Error: Input file '{input_path}' does not exist.")
        return False
    if output_path is None:
        output_path = os.path.splitext(input_path)[0] + ext_map[output_format]
    try:
        if verbose:
            print(f"Reading input file: {input_path}")
        t0 = time.perf_counter()
        src = oiio.ImageBuf(input_path)
        if src.has_error:
            print(f"Error: Could not open input file '{input_path}'. {src.geterror()}")
            return False
        t_open = time.perf_counter()
        spec = src.spec()
        if verbose:
            print(f"Image dimensions: {spec.width}x{spec.height}, Channels: {spec.nchannels}")
            print(f"Original format: {spec.format}")
        if output_format in ("exr", "tex"):
            target_type = oiio.HALF if half_precision else oiio.FLOAT
        else:
            target_type = oiio.UINT8
        if verbose:
            print(f"Converting to {target_type} format")
        out_spec = src.specmod()
        if output_format in ("exr", "tex"):
            out_spec.tile_width = 256
            out_spec.tile_height = 256
        else:
            out_spec.tile_width = 0
            out_spec.tile_height = 0
        if output_format in ("exr", "tex", "tiff", "tif"):
            out_spec.attribute("compression", compression)
        out_spec.attribute("Software", "METAL ImageConverter - Generic")
        out_spec.attribute("ImageDescription", f"Converted from {os.path.basename(input_path)}")
        if not src.write(output_path, target_type, output_format):
            print(f"Error: Could not write image data. {src.geterror()}")
            return False
        t_done = time.perf_counter()
        print(f"  [OIIO] {os.path.basename(input_path)}  open={t_open-t0:.2f}s  write={t_done-t_open:.2f}s  total={t_done-t0:.2f}s")
        if verbose:
            print(f"Successfully converted '{input_path}' to '{output_path}'")
            if output_format in ("exr", "tex", "tiff", "tif"):
                print(f"Output compression: {compression}")
            if output_format in ("exr", "tex"):
                print(f"Output precision: {'16-bit' if half_precision else '32-bit'} float")
        return True
    except Exception as e:
        print(f"Error during conversion: {str(e)}")
        return False


def tex_to_png(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "png", verbose=verbose)

def tex_to_jpeg(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "jpeg", verbose=verbose)

def tex_to_jpg(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "jpg", verbose=verbose)

def tex_to_bmp(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "bmp", verbose=verbose)

def tex_to_tiff(input_path, output_path=None, compression="zip", verbose=False):
    return convert_image(input_path, output_path, "tiff", compression=compression, verbose=verbose)

def tex_to_tif(input_path, output_path=None, compression="zip", verbose=False):
    return convert_image(input_path, output_path, "tif", compression=compression, verbose=verbose)

def exr_to_png(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "png", verbose=verbose)

def exr_to_jpeg(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "jpeg", verbose=verbose)

def exr_to_jpg(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "jpg", verbose=verbose)

def exr_to_bmp(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "bmp", verbose=verbose)

def exr_to_tiff(input_path, output_path=None, compression="zip", verbose=False):
    return convert_image(input_path, output_path, "tiff", compression=compression, verbose=verbose)

def exr_to_tif(input_path, output_path=None, compression="zip", verbose=False):
    return convert_image(input_path, output_path, "tif", compression=compression, verbose=verbose)

def png_to_exr(input_path, output_path=None, compression="zip", half_precision=False, bit_depth=32, verbose=False):
    if bit_depth == 16:
        half_precision = True
    return convert_image(input_path, output_path, "exr", compression, half_precision, verbose)

def png_to_tex(input_path, output_path=None, compression="zip", half_precision=False, verbose=False):
    return convert_image(input_path, output_path, "tex", compression, half_precision, verbose)

def png_to_jpeg(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "jpeg", verbose=verbose)

def png_to_jpg(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "jpg", verbose=verbose)

def png_to_bmp(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "bmp", verbose=verbose)

def png_to_tiff(input_path, output_path=None, compression="zip", verbose=False):
    return convert_image(input_path, output_path, "tiff", compression=compression, verbose=verbose)

def png_to_tif(input_path, output_path=None, compression="zip", verbose=False):
    return convert_image(input_path, output_path, "tif", compression=compression, verbose=verbose)

def jpeg_to_exr(input_path, output_path=None, compression="zip", half_precision=False, verbose=False):
    return convert_image(input_path, output_path, "exr", compression, half_precision, verbose)

def jpeg_to_tex(input_path, output_path=None, compression="zip", half_precision=False, verbose=False):
    return convert_image(input_path, output_path, "tex", compression, half_precision, verbose)

def jpeg_to_png(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "png", verbose=verbose)

def jpeg_to_jpg(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "jpg", verbose=verbose)

def jpeg_to_bmp(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "bmp", verbose=verbose)

def jpeg_to_tiff(input_path, output_path=None, compression="zip", verbose=False):
    return convert_image(input_path, output_path, "tiff", compression=compression, verbose=verbose)

def jpeg_to_tif(input_path, output_path=None, compression="zip", verbose=False):
    return convert_image(input_path, output_path, "tif", compression=compression, verbose=verbose)

def jpg_to_exr(input_path, output_path=None, compression="zip", half_precision=False, verbose=False):
    return convert_image(input_path, output_path, "exr", compression, half_precision, verbose)

def jpg_to_tex(input_path, output_path=None, compression="zip", half_precision=False, verbose=False):
    return convert_image(input_path, output_path, "tex", compression, half_precision, verbose)

def jpg_to_png(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "png", verbose=verbose)

def jpg_to_jpeg(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "jpeg", verbose=verbose)

def jpg_to_bmp(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "bmp", verbose=verbose)

def jpg_to_tiff(input_path, output_path=None, compression="zip", verbose=False):
    return convert_image(input_path, output_path, "tiff", compression=compression, verbose=verbose)

def jpg_to_tif(input_path, output_path=None, compression="zip", verbose=False):
    return convert_image(input_path, output_path, "tif", compression=compression, verbose=verbose)

def bmp_to_exr(input_path, output_path=None, compression="zip", half_precision=False, verbose=False):
    return convert_image(input_path, output_path, "exr", compression, half_precision, verbose)

def bmp_to_tex(input_path, output_path=None, compression="zip", half_precision=False, verbose=False):
    return convert_image(input_path, output_path, "tex", compression, half_precision, verbose)

def bmp_to_png(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "png", verbose=verbose)

def bmp_to_jpeg(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "jpeg", verbose=verbose)

def bmp_to_jpg(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "jpg", verbose=verbose)

def bmp_to_tiff(input_path, output_path=None, compression="zip", verbose=False):
    return convert_image(input_path, output_path, "tiff", compression=compression, verbose=verbose)

def bmp_to_tif(input_path, output_path=None, compression="zip", verbose=False):
    return convert_image(input_path, output_path, "tif", compression=compression, verbose=verbose)

def tiff_to_exr(input_path, output_path=None, compression="zip", half_precision=False, bit_depth="32 bit", verbose=False):
    if bit_depth == "16 bit":
        half_precision = True
    return convert_image(input_path, output_path, "exr", compression, half_precision, verbose)

def tiff_to_tex(input_path, output_path=None, compression="zip", half_precision=False, verbose=False):
    return convert_image(input_path, output_path, "tex", compression, half_precision, verbose)

def tiff_to_png(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "png", verbose=verbose)

def tiff_to_jpeg(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "jpeg", verbose=verbose)

def tiff_to_jpg(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "jpg", verbose=verbose)

def tiff_to_bmp(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "bmp", verbose=verbose)

def tiff_to_tif(input_path, output_path=None, compression="zip", verbose=False):
    return convert_image(input_path, output_path, "tif", compression=compression, verbose=verbose)

def tif_to_exr(input_path, output_path=None, compression="zip", half_precision=False, bit_depth="32 bit", verbose=False):
    if bit_depth == "16 bit":
        half_precision = True
    return convert_image(input_path, output_path, "exr", compression, half_precision, verbose)

def tif_to_tex(input_path, output_path=None, compression="zip", half_precision=False, verbose=False):
    return convert_image(input_path, output_path, "tex", compression, half_precision, verbose)

def tif_to_png(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "png", verbose=verbose)

def tif_to_jpeg(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "jpeg", verbose=verbose)

def tif_to_jpg(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "jpg", verbose=verbose)

def tif_to_bmp(input_path, output_path=None, verbose=False):
    return convert_image(input_path, output_path, "bmp", verbose=verbose)

def tif_to_tiff(input_path, output_path=None, compression="zip", verbose=False):
    return convert_image(input_path, output_path, "tiff", compression=compression, verbose=verbose)

def tex_to_exr(
    input_path: str,
    output_path: Optional[str] = None,
    compression: str = "zip",
    bit_depth: str = "32 bit",
    verbose: bool = False
) -> bool:
    """
    Convert a .tex file to .exr format using OpenImageIO.

    Args:
        input_path (str): Path to the input .tex file
        output_path (str, optional): Path for the output .exr file.
        compression (str): Compression method for EXR file.
            Available options for EXR: 'none', 'rle', 'zip', 'zips', 'piz', 'pxr24', 'b44', 'b44a', 'dwaa', 'dwab'
            For TIFF: 'none', 'lzw', 'zip', 'packbits', 'jpeg', 'ccittrle', 'ccittfax3', 'ccittfax4', 'next', 'thunderscan'
        bit_depth (str): Output bit depth. Options: '16 bit', '32 bit'
        verbose (bool): Print progress messages

    Returns:
        bool: True if conversion successful, False otherwise
    """
    if not os.path.exists(input_path):
        print(f"Error: Input file '{input_path}' does not exist.")
        return False
    if not input_path.lower().endswith('.tex'):
        print(f"Warning: Input file '{input_path}' does not have .tex extension.")
    if output_path is None:
        output_path = os.path.splitext(input_path)[0] + '.exr'
    bit_depth_map = {
        "16 bit": oiio.HALF,
        "32 bit": oiio.FLOAT,
    }
    norm_bit = str(bit_depth).strip().lower()
    if norm_bit not in bit_depth_map:
        print(f"Error: Unsupported bit_depth '{bit_depth}'. Use '16 bit' or '32 bit'.")
        return False
    target_type = bit_depth_map[norm_bit]
    try:
        if verbose:
            print(f"Reading .tex file: {input_path}")
        t0 = time.perf_counter()
        src = oiio.ImageBuf(input_path)
        if src.has_error:
            print(f"Error: Could not open input file '{input_path}'. {src.geterror()}")
            return False
        t_open = time.perf_counter()
        spec = src.spec()
        if verbose:
            print(f"Image dimensions: {spec.width}x{spec.height}, Channels: {spec.nchannels}")
            print(f"Original format: {spec.format}")
        out_spec = src.specmod()
        out_spec.tile_width = 256
        out_spec.tile_height = 256
        out_spec.attribute("compression", compression)
        out_spec.attribute("Software", "METAL ImageConverter - TEX to EXR")
        out_spec.attribute("ImageDescription", f"Converted from {os.path.basename(input_path)}")
        if not src.write(output_path, target_type, "exr"):
            print(f"Error: Could not write image data. {src.geterror()}")
            return False
        t_done = time.perf_counter()
        print(f"  [OIIO] {os.path.basename(input_path)}  open={t_open-t0:.2f}s  write={t_done-t_open:.2f}s  total={t_done-t0:.2f}s")
        if verbose:
            print(f"Successfully converted '{input_path}' to '{output_path}'")
            print(f"Output compression: {compression}")
            print(f"Output precision: {'16-bit float' if target_type == oiio.HALF else '32-bit float'}")
        return True
    except Exception as e:
        print(f"Error during conversion: {str(e)}")
        return False
    
def exr_to_tex(
    input_path: str,
    output_path: Optional[str] = None,
    compression: Optional[str] = None,
    half_precision: bool = True,
    channels: Optional[str] = None,
    verbose: bool = False
) -> bool:
    """
    Convert a single .exr file to .tex format using txmake.
    Args:
        input_path (str): Source .exr file path.
        output_path (str, optional): Destination .tex file path. If None, replaces extension with .tex.
        compression (str, optional): EXR compression for txmake. None uses DEFAULT_TEX_COMPRESSION.
        half_precision (bool): Use half float (default: True).
        channels (str, optional): txmake -ch selection, e.g. '0' to keep only the
            first channel of a monochrome mask stored as RGB/RGBA. None keeps all.
        verbose (bool): Print command and progress.
    Returns:
        bool: True if conversion successful, False otherwise.
    """
    if not os.path.exists(input_path):
        print(f"Error: Input file '{input_path}' does not exist.")
        return False

    txmake_exe = _resolve_txmake()
    if not txmake_exe:
        print("Error: txmake not found. Set RMANTREE to a valid RenderMan install.")
        return False

    base, ext = os.path.splitext(os.path.basename(input_path))
    if ext.lower() == ".tex":
        print(f"Input file '{input_path}' is already a .tex file.")
        return False

    destfile = output_path or os.path.join(os.path.dirname(input_path), f"{base}.tex")

    # Choose float/half and ocio conversion based on filename
    if "COL" in base:
        float_flag = "-half"
        ocio_convert = '"ACES - ACEScg" "ACES - ACEScg"'
    elif "ZDISP" in base:
        float_flag = "-float"
        ocio_convert = '"Utility - Raw" "ACES - ACEScg"'
    else:
        float_flag = "-half" if half_precision else "-float"
        ocio_convert = '"Utility - Raw" "ACES - ACEScg"'

    cmd = _build_txmake_cmd(
        txmake_exe, input_path, destfile,
        float_flag=float_flag,
        ocio_convert=ocio_convert,
        compression=compression,
        channels=channels,
        verbose=verbose,
    )
    success = _run_txmake(cmd, input_path, verbose=verbose)
    if success and verbose:
        print(f"Converted {input_path} -> {destfile}")
    return success


def hdr_to_exr(
    input_path: str,
    output_path: Optional[str] = None,
    compression: Optional[str] = None,
    half_precision: bool = True,
    channels: Optional[str] = None,
    verbose: bool = False
) -> bool:
    """
    Convert a single .hdr file to .exr format using txmake.
    Args:
        input_path (str): Source .hdr file path.
        output_path (str, optional): Destination .exr file path. If None, replaces extension with .exr.
        compression (str, optional): EXR compression for txmake. None uses DEFAULT_TEX_COMPRESSION.
        half_precision (bool): Use half float (default: True).
        channels (str, optional): txmake -ch selection. None keeps all channels.
        verbose (bool): Print command and progress.
    Returns:
        bool: True if conversion successful, False otherwise.
    """
    if not os.path.exists(input_path):
        print(f"Error: Input file '{input_path}' does not exist.")
        return False

    txmake_exe = _resolve_txmake()
    if not txmake_exe:
        print("Error: txmake not found. Set RMANTREE to a valid RenderMan install.")
        return False

    base, ext = os.path.splitext(os.path.basename(input_path))
    if ext.lower() == ".exr":
        print(f"Input file '{input_path}' is already a .exr file.")
        return False

    destfile = output_path or os.path.join(os.path.dirname(input_path), f"{base}.exr")

    # Choose float/half and ocio conversion based on filename
    if "COL" in base:
        float_flag = "-half"
        ocio_convert = '"ACES - ACEScg" "ACES - ACEScg"'
    elif "ZDISP" in base:
        float_flag = "-float"
        ocio_convert = '"Utility - Raw" "ACES - ACEScg"'
    else:
        float_flag = "-half" if half_precision else "-float"
        ocio_convert = '"Utility - Raw" "ACES - ACEScg"'

    cmd = _build_txmake_cmd(
        txmake_exe, input_path, destfile,
        float_flag=float_flag,
        ocio_convert=ocio_convert,
        compression=compression,
        channels=channels,
        verbose=verbose,
    )
    success = _run_txmake(cmd, input_path, verbose=verbose)
    if success and verbose:
        print(f"Converted {input_path} -> {destfile}")
    return success


def hdr_to_tex(
    input_path: str,
    output_path: Optional[str] = None,
    compression: Optional[str] = None,
    half_precision: bool = True,
    channels: Optional[str] = None,
    verbose: bool = False
) -> bool:
    """
    Convert a single .hdr file to .tex format using txmake, with HDRI support.
    Args:
        input_path (str): Source .hdr file path.
        output_path (str, optional): Destination .tex file path. If None, replaces extension with .tex.
        compression (str, optional): EXR compression for txmake. None uses DEFAULT_TEX_COMPRESSION.
        half_precision (bool): Use half float (default: True).
        channels (str, optional): txmake -ch selection. None keeps all channels.
        verbose (bool): Print command and progress.
    Returns:
        bool: True if conversion successful, False otherwise.
    """
    if not os.path.exists(input_path):
        print(f"Error: Input file '{input_path}' does not exist.")
        return False

    txmake_exe = _resolve_txmake()
    if not txmake_exe:
        print("Error: txmake not found. Set RMANTREE to a valid RenderMan install.")
        return False

    base, ext = os.path.splitext(os.path.basename(input_path))
    if ext.lower() == ".tex":
        print(f"Input file '{input_path}' is already a .tex file.")
        return False

    destfile = output_path or os.path.join(os.path.dirname(input_path), f"{base}.tex")
    name_low = base.lower()

    if "col" in name_low:
        float_flag = "-half"
        ocio_convert = '"ACES - ACEScg" "ACES - ACEScg"'
        envlatl = ""
    elif "zdisp" in name_low:
        float_flag = "-float"
        ocio_convert = '"Utility - Raw" "ACES - ACEScg"'
        envlatl = ""
    elif "hdri" in name_low:
        float_flag = "-float"
        ocio_convert = '"Utility - Linear - sRGB" "ACES - ACEScg"'
        envlatl = "-envlatl"
    else:
        float_flag = "-half" if half_precision else "-float"
        ocio_convert = '"Utility - Raw" "ACES - ACEScg"'
        envlatl = ""

    cmd = _build_txmake_cmd(
        txmake_exe, input_path, destfile,
        float_flag=float_flag,
        ocio_convert=ocio_convert,
        compression=compression,
        channels=channels,
        extra_flags=envlatl,
        verbose=verbose,
    )
    success = _run_txmake(cmd, input_path, verbose=verbose)
    if success and verbose:
        print(f"Converted {input_path} -> {destfile}")
    return success


def _resolve_rawtoaces() -> Optional[str]:
    """
    Resolve the full path to rawtoaces.exe.

    RAWTOACES (a full path to the exe, or the directory holding it) wins, so a
    dev box can point at a newer build; otherwise the studio install, otherwise
    whatever is on PATH.
    """
    exe_name = "rawtoaces.exe" if os.name == "nt" else "rawtoaces"
    candidates = []
    override = os.environ.get("RAWTOACES")
    if override:
        override_path = Path(override)
        candidates.append(override_path if override_path.suffix else override_path / exe_name)
    candidates.append(Path(RAWTOACES_DIR) / exe_name)
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return shutil.which(exe_name)


def _rawtoaces_env(exe_path: str) -> dict:
    """
    Environment for a rawtoaces run.

    rawtoaces looks for its spectral datasets under AMPAS_DATA_PATH and falls
    back to a hardcoded /usr/local path that exists on no Windows machine. With
    mat-method 1 nothing is read from there, but pointing it at the data folder
    shipped beside the exe keeps the other methods usable and stops rawtoaces
    complaining about a missing directory.
    """
    env = dict(os.environ)
    if not env.get("AMPAS_DATA_PATH"):
        env["AMPAS_DATA_PATH"] = str(Path(exe_path).parent / "data")
    return env


def _run_rawtoaces(exe_path: str, raw_path: str, verbose: bool = False) -> bool:
    """Demosaic one RAW in place; the ACES EXR lands beside `raw_path`."""
    cmd = [
        exe_path,
        "--wb-method", RAWTOACES_WB_METHOD,
        "--mat-method", RAWTOACES_MAT_METHOD,
    ]
    if verbose:
        cmd.append("-v")
        print("  [rawtoaces] " + " ".join(cmd + [raw_path]))
    cmd.append(raw_path)

    t0 = time.perf_counter()
    result = subprocess.run(
        cmd, capture_output=not verbose, text=True, env=_rawtoaces_env(exe_path)
    )
    elapsed = time.perf_counter() - t0
    if result.returncode == 0:
        print(f"  [rawtoaces] {os.path.basename(raw_path)}  decode={elapsed:.2f}s")
        return True

    print(f"Error: rawtoaces failed with exit code {result.returncode} ({elapsed:.2f}s)")
    if not verbose and result.stderr:
        print(result.stderr)
    return False


def _decode_raw_to_aces(input_path: str, verbose: bool = False):
    """
    Run rawtoaces and return (aces_exr_path, tempdir_to_clean, ok).

    rawtoaces writes its result next to the input, which is wrong twice over for
    a batch tool: plate and reference folders are routinely read-only, and an
    artist who already ran raw2exr has a <stem>_aces.exr sitting there that is
    not ours to overwrite or delete. Both cases divert to a temp copy, which
    costs one file copy and leaves the source folder untouched.
    """
    exe_path = _resolve_rawtoaces()
    if not exe_path:
        print(
            "Error: rawtoaces not found. Set RAWTOACES to a rawtoaces install "
            f"or check {RAWTOACES_DIR}."
        )
        return None, None, False

    source = Path(input_path)
    sidecar = source.with_name(source.stem + RAWTOACES_SUFFIX)

    if not sidecar.exists():
        if _run_rawtoaces(exe_path, str(source), verbose=verbose) and sidecar.exists():
            return str(sidecar), None, True
        if verbose:
            print(f"  [rawtoaces] in-place decode unavailable for {source.name}, retrying in a temp copy")

    # Either the source folder is read-only, or a foreign _aces.exr is already
    # there. Decode a copy in scratch space instead.
    tempdir = tempfile.mkdtemp(prefix="texconv_raw_")
    try:
        staged = Path(tempdir) / source.name
        shutil.copy2(str(source), str(staged))
    except Exception as exc:
        print(f"Error: could not stage '{input_path}' for decoding: {exc}")
        shutil.rmtree(tempdir, ignore_errors=True)
        return None, None, False

    staged_sidecar = staged.with_name(staged.stem + RAWTOACES_SUFFIX)
    try:
        decoded = _run_rawtoaces(exe_path, str(staged), verbose=verbose)
    except Exception as exc:
        print(f"Error: rawtoaces could not be run for '{input_path}': {exc}")
        decoded = False
    if decoded and staged_sidecar.exists():
        return str(staged_sidecar), tempdir, True

    shutil.rmtree(tempdir, ignore_errors=True)
    print(f"Error: rawtoaces produced no output for '{input_path}'.")
    return None, None, False


def raw_to_exr(
    input_path: str,
    output_path: Optional[str] = None,
    compression: str = "zip",
    bit_depth: str = "16 bit",
    verbose: bool = False
) -> bool:
    """
    Convert a camera RAW (.cr2/.cr3) to a linear ACES2065-1 (AP0) .exr.

    rawtoaces does the demosaic and colour transform; OpenImageIO then rewrites
    the result to `output_path` so the compression and bit depth chosen in the UI
    are actually applied -- rawtoaces always emits uncompressed half, which for a
    30MP frame is ~180 MB on disk.

    Args:
        input_path (str): Source .cr2/.cr3 file path.
        output_path (str, optional): Destination .exr path. Defaults to the
            input path with an .exr extension.
        compression (str): EXR compression, e.g. 'zip', 'piz', 'dwaa', 'none'.
        bit_depth (str): '16 bit' (half) or '32 bit' (float). rawtoaces decodes
            to half, so '32 bit' only doubles the file size -- '16 bit' is the
            default here for that reason.
        verbose (bool): Print progress messages.

    Returns:
        bool: True if conversion successful, False otherwise.
    """
    if not os.path.exists(input_path):
        print(f"Error: Input file '{input_path}' does not exist.")
        return False

    ext = os.path.splitext(input_path)[1].lower()
    if ext not in RAW_EXTENSIONS:
        print(
            f"Warning: Input file '{input_path}' is not a supported camera RAW "
            f"({', '.join(sorted(RAW_EXTENSIONS))})."
        )

    bit_depth_map = {
        "16 bit": oiio.HALF,
        "32 bit": oiio.FLOAT,
    }
    norm_bit = str(bit_depth).strip().lower()
    if norm_bit not in bit_depth_map:
        print(f"Error: Unsupported bit_depth '{bit_depth}'. Use '16 bit' or '32 bit'.")
        return False
    target_type = bit_depth_map[norm_bit]

    if output_path is None:
        output_path = os.path.splitext(input_path)[0] + ".exr"

    aces_path = None
    tempdir = None
    t0 = time.perf_counter()
    try:
        aces_path, tempdir, ok = _decode_raw_to_aces(input_path, verbose=verbose)
        if not ok:
            return False
        if verbose:
            print(f"Reading decoded ACES file: {aces_path}")
            if target_type == oiio.FLOAT:
                print("Note: rawtoaces decodes to half float; '32 bit' only widens the container.")
        t_decoded = time.perf_counter()
        src = oiio.ImageBuf(aces_path)
        if src.has_error:
            print(f"Error: Could not open decoded file '{aces_path}'. {src.geterror()}")
            return False
        spec = src.spec()
        if verbose:
            print(f"Image dimensions: {spec.width}x{spec.height}, Channels: {spec.nchannels}")
            print(f"Decoded format: {spec.format}")

        # specmod() keeps the chromaticities rawtoaces wrote, which are the only
        # record that these pixels are AP0 and not the ACEScg every other output
        # of this tool carries. Those must survive whatever happens below.
        out_spec = src.specmod()
        out_spec.tile_width = 256
        out_spec.tile_height = 256

        # rawtoaces also sets acesImageContainerFlag, which promises a
        # SMPTE ST 2065-4 ACES Container -- and that spec mandates uncompressed
        # 16-bit, so OpenImageIO hard-refuses to write the file at all with any
        # compression set ("Cannot output non-compliant ACES Container in
        # 'strict' mode"). A 30MP frame is ~180 MB uncompressed, which is not
        # what anyone picking "zip" in the UI is asking for. So: keep the flag
        # only when the requested compression genuinely satisfies the container,
        # and otherwise drop the flag and write an ordinary EXR that still
        # carries the AP0 chromaticities.
        normalized_compression = (compression or "none").strip().lower()
        if normalized_compression != "none":
            out_spec.erase_attribute("acesImageContainerFlag")
            if verbose:
                print(
                    "Note: dropping acesImageContainerFlag so "
                    f"'{normalized_compression}' compression can be applied; "
                    "ACES AP0 chromaticities are preserved."
                )
        out_spec.attribute("compression", compression)
        out_spec.attribute("Software", "METAL ImageConverter - RAW to EXR")
        out_spec.attribute("ImageDescription", f"Converted from {os.path.basename(input_path)}")
        if not src.write(output_path, target_type, "exr"):
            print(f"Error: Could not write image data. {src.geterror()}")
            return False
        t_done = time.perf_counter()
        print(
            f"  [OIIO] {os.path.basename(input_path)}  decode={t_decoded-t0:.2f}s  "
            f"write={t_done-t_decoded:.2f}s  total={t_done-t0:.2f}s"
        )
        if verbose:
            print(f"Successfully converted '{input_path}' to '{output_path}'")
            print(f"Output compression: {compression}")
            print(f"Output precision: {'16-bit float' if target_type == oiio.HALF else '32-bit float'}")
            print("Output colour space: linear ACES2065-1 (AP0)")
        return True
    except Exception as e:
        print(f"Error during conversion: {str(e)}")
        return False
    finally:
        if tempdir:
            shutil.rmtree(tempdir, ignore_errors=True)
        elif aces_path and os.path.exists(aces_path):
            # Decoded in place -- the sidecar is ours, so do not leave it behind
            # next to the artist's RAW.
            try:
                os.remove(aces_path)
            except OSError:
                pass


def cr2_to_exr(input_path, output_path=None, compression="zip", bit_depth="16 bit", verbose=False):
    return raw_to_exr(input_path, output_path, compression=compression, bit_depth=bit_depth, verbose=verbose)


def cr3_to_exr(input_path, output_path=None, compression="zip", bit_depth="16 bit", verbose=False):
    return raw_to_exr(input_path, output_path, compression=compression, bit_depth=bit_depth, verbose=verbose)
