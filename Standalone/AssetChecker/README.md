# AssetChecker - A METAL pipeline QC tool

QC step to create turntable renders using Houdini templates in the backend

## Project Structure

```
my-python-qt-tool
├── src
│   ├── main.py                # Entry point of the application
│   ├── ui
│   │   └── main_window.ui     # UI layout designed with Qt Designer
│   ├── controllers
│   │   └── main_controller.py  # Manages interactions between UI and data model
│   ├── models
│   │   └── data_model.py      # Represents the data structure used in the application
│   └── resources
│       └── styles.qss         # Stylesheet for the application
├── requirements.txt           # Lists project dependencies
├── # Asset Checker CLI Tool

A command-line tool for automating Houdini asset checking workflows using Deadline or local execution.

## Features

- Automated Houdini workflow execution
- Deadline integration for render farm submission
- Local execution fallback
- USD file path configuration
- Configurable render settings
- Template-based workflow

## Installation

1. Ensure you have Python 3.6+ installed
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

## Usage

### Command Line Arguments

The tool accepts the following arguments based on your `assetChecker.py` configuration:

```bash
python src/asset_checker_cli.py [options]
```

#### Required Arguments:
- `-m, --master`: Path to the USD master file
- `-out, --output`: Path to the output directory
- `-template, --template`: Path to the Houdini QC template file

#### Optional Arguments:
- `-trn, --turntable`: Turntable rotation (0=Default, 1=Disable) [default: 1]
- `-fpr, --frames-per-rig`: Frames to render per rig (4,8,16,32) [default: 8]
- `-hdr, --hdri`: HDRI lighting (sunny,overcast,custom) [default: sunny]
- `-res, --resolution`: Render resolution (1920x1080,1280x720) [default: 1920x1080]
- `-smin, --samples-min`: Minimum samples per pixel (4-16) [default: 4]
- `-smax, --samples-max`: Maximum samples per pixel (4-16) [default: 16]
- `-pass, --render-pass`: Render pass (beauty,grey,ref,beautyRef,greyRef,beautyGreyRef) [default: beauty]
- `--deadline-bin`: Path to Deadline command binary [default: deadlinecommand]
- `--houdini-bin`: Path to Houdini Python binary [default: hython]
- `--dry-run`: Print commands without executing them

### Example Usage

Using your default configuration:
```bash
python src/asset_checker_cli.py ^
    -m "C:/usd/usd_master.usd" ^
    -out "C:/usd/output" ^
    -template "Q:/METAL/templates/QC/test/assetChecker_prman.hip"
```

With custom settings:
```bash
python src/asset_checker_cli.py ^
    -m "C:/path/to/your/asset.usd" ^
    -out "C:/output/directory" ^
    -template "C:/path/to/template.hip" ^
    -res "1280x720" ^
    -hdr "overcast" ^
    -fpr 16 ^
    -pass "beautyRef"
```

Using the batch file launcher:
```bash
asset_checker.bat -m "C:/usd/usd_master.usd" -out "C:/usd/output" -template "Q:/METAL/templates/QC/test/assetChecker_prman.hip"
```

Dry run to see what would be executed:
```bash
python src/asset_checker_cli.py --dry-run -m "C:/usd/usd_master.usd" -out "C:/usd/output" -template "Q:/METAL/templates/QC/test/assetChecker_prman.hip"
```

## What the Tool Does

1. **Validates Input**: Checks that all required files exist and creates output directory if needed
2. **Loads Houdini Template**: Opens the specified Houdini template file
3. **Sets USD Paths**: 
   - Sets `/stage/Master_USD_IN.filepath1` to the USD master file
   - Sets `/obj/geo1/usdimport1.filepath1` to the USD master file
4. **Cooks Node**: Forces cooking of `/obj/center_frame_py` node
5. **Saves Result**: Saves the processed Houdini file with timestamp
6. **Execution Methods**:
   - **Deadline**: Submits job to render farm (preferred)
   - **Local**: Runs directly on local machine (fallback)

## Output

The tool creates:
- Processed Houdini file: `{output_directory}/asset_checker_{timestamp}.hip`
- Execution script: `{output_directory}/scripts/asset_checker_{timestamp}.py`
- Console output with workflow progress

## Requirements

- Python 3.6+
- Houdini with `hython` in PATH
- Deadline (optional, for render farm submission)
- Access to USD files and Houdini templates

## Troubleshooting

### Common Issues:

1. **"USD master file not found"**: Check the path to your USD file
2. **"Houdini template file not found"**: Verify the template path exists
3. **"Node not found" warnings**: The Houdini template may have different node paths
4. **Deadline submission fails**: Tool will fallback to local execution

### Debug Options:

- Use `--dry-run` to see commands without execution
- Check console output for detailed error messages
- Verify Houdini and Deadline are in system PATH

## File Structure

```
AssetChecker/
├── src/
│   ├── asset_checker_cli.py      # Main CLI tool
│   └── utils/
│       └── assetChecker.py       # Original configuration
├── asset_checker.bat             # Windows batch launcher
├── example_usage.py              # Usage examples
├── requirements.txt              # Python dependencies
└── README.md                     # This file
```                  # Documentation for the project
└── .gitignore                 # Specifies files to ignore by Git
```

## Setup Instructions

1. Clone the repository:
   ```
   git clone https://github.com/yourusername/my-python-qt-tool.git
   cd my-python-qt-tool
   ```

2. Create a virtual environment (optional but recommended):
   ```
   python -m venv venv
   source venv/bin/activate  # On Windows use `venv\Scripts\activate`
   ```

3. Install the required dependencies:
   ```
   pip install -r requirements.txt
   ```

## Usage

To run the application, execute the following command:
```
python src/main.py
```