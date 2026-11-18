from func import converter


def run():
    """
    Main entry point for the ImageConverter application.
    This function initializes the application and starts the GUI.
    """

    input_file = "Q:/public/Dinu/kntr/charSambaDeer/TEST/tex/COL_1001_out.tx"
    output_file = "Q:/public/Dinu/kntr/charSambaDeer/TEST/tex/COL_1001.exr"
    # converter.tex_to_exr(
    #     input_path=input_file,
    #     output_path=output_file,
    #     compression="zip",
    #     half_precision=False,
    #     verbose=True
    # )
    converter.exr_to_tx(
        input_path=output_file,
        output_path=input_file,
        compression="zip",
        half_precision=False,
        verbose=True
    )

run()

