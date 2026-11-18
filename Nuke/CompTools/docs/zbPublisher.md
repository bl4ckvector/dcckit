# zbPublisher / Ingester

## Overview
**zbPublisher** (and its core tool, **Ingester**) is a file transfer and pipeline ingestion tool. It is designed to safely copy, move, or hard-link files from external vendor directories, client drives, or temp folders into the strict directory structure of the ZebuFX pipeline.

Rather than expecting artists to manually dig through network paths and copy/paste files, Ingester provides a preset-driven UI to ensure files always land in the correct location with standardized naming conventions.

## Features

### 1. Preset-Driven Transfers
Ingester relies entirely on an external configuration file (`Ingest_Presets.json`). This file defines the destination paths and the method of transfer.
When you select a destination preset (e.g., `Original Plate` or `Roto`), the tool configures itself automatically.

### 2. File Transfer Methods
Depending on the JSON preset configuration, Ingester performs one of three actions when processing files:
* **Copy**: Standard copy using system utilities.
* **Move**: Moves the file, deleting the source.
* **HardLink**: Creates a zero-byte NTFS hard link to the source file. This is exceptionally fast and saves disk space when "ingesting" plates that already exist on the same drive.

### 3. Smart Sequence Detection & Renaming
When a file path is provided to Ingester, it parses the sequence padding (e.g., `%04d` or `####`). It gathers the entire sequence of files automatically. 
Furthermore, the JSON preset can specify `fileName` and `foldName` templates. If defined, Ingester will automatically rename the ingested files and construct a new folder utilizing environment tokens (`{seq}`, `{shot}`, `{version}`, `{subType}`, `{subName}`).

### 4. Automatic Versioning
If Ingester detects that files already exist at the destination path, it will prompt the user with a conflict warning. The user can choose to **Overwrite** the existing files or automatically **Version Up**. If Version Up is chosen, Ingester will scan the destination, find the highest existing version (e.g., `v001`), and safely push the new files into `v002`.

### 5. Multi-Threaded Execution
File transfers are executed asynchronously using a `ThreadPoolExecutor`. This ensures that ingesting large EXR sequences or moving heavy files doesn't freeze the Nuke GUI. A progress bar tracks the transfer in real-time.

## Usage Guide

1. Create an **Ingester** node. Connect its input to a Read node that points to the file(s) you wish to ingest.
2. Select your destination from the **To** dropdown menu.
3. If the preset requires it, fill out the **subType**, **subName**, or **subLayer** fields. 
4. Check or uncheck **Folder**. If checked, Ingester will ingest the entire parent folder of the source file, rather than just the specific sequence.
5. Click **Fetch**. Ingester will evaluate the paths and display a preview of the source and destination in the info box below. Verify that no tokens are listed as "Unresolved".
6. Click **Ingest**. A progress bar will appear, and the files will be transferred to the pipeline directory.

## JSON Preset Structure

The behavior of Ingester is controlled by `Ingest_Presets.json`. Understanding its structure is vital for Pipeline TDs adding new ingestion routes.

* **`Ingest_Presets`**: The root object.
  * **`Preset Name`** (e.g., `"Roto"`): This becomes the label in the **To** dropdown menu.
    * **`Comment`**: Text that appears as a tooltip when hovering over the preset name.
    * **`destination`**: The absolute or token-resolved base path where files should be deposited (e.g., `"{shotPath}/publish/comp/roto"`).
    * **`type`**: The transfer method. Must be exactly `"copy"`, `"move"`, or `"hardLink"`.
    * **`subType`** (Optional): An array of strings (e.g., `["Char", "Prop", "Bgnd"]`). If provided, it activates a dropdown menu in the UI.
    * **`subName`** (Optional): Activates a text input field in the UI. If a string is provided here, it acts as the default text.
    * **`subLayer`** (Optional): Activates a text input field intended for layer numbers.
    * **`foldName`** (Optional): A token-based template used to generate the final sub-folder name (e.g., `"ROTO_{seq}_{shot}_{subType}{subName}L{subLayer}_{version}"`).
    * **`fileName`** (Optional): A token-based template used to rename the individual files during transfer.
