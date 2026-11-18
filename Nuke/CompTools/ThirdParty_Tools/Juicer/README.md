# Juicer Render

## Overview
Juicer is a Render manager for Nuke, allowing you to queue and manage render tasks across multiple Nuke instances (backgroud terminal processes). It provides a UI panel that tracks jobs in a SQLite database, enforces concurrency limits, and offers auto‑retry, pause/resume, and post‑render actions.
`
## Features
- Submission window with overwrite warning and other useful messages
- Queue tasks and split framerange into child chunks
- Configurable max concurrent Nuke processes
- Detailed per‑task progress UI
- Pause/resume using Windows process suspension/resumption
- Auto‑retry (up to 2 attempts) on failure/crash
- Post‑render system actions: nothing, restart, shutdown, sleep, hibernate
- Thread‑safe UI updates and database operations
- Persistent SQLite job store (status, frame range, PID, etc.)
- Expandable chunk view for parallel tasks
- Keyboard‑friendly controls (open folder, pause, stop, retry)

## Installation
1. Place the `Juicer` folder in a directory that is on your Nuke Plugin Path (usually inside your `~/.nuke` folder).  
2. Restart Nuke.

## Tested ON
1. Nuke 16.1v3 (should work on all above versions)
2. Windows 11 (should work on win10)

## Usage
1. Submit render via `F5` or `Render > Juice selected`.
2. Open the Juicer panel (`panels > JuicerRender`).  
3. Set **Max Concurrent** processes using the spin box.  
4. Choose an **After Render** action (nothing, restart, shutdown, sleep, hibernate).  
5. Press **Refresh** to sync the UI with the internal database.  
6. Monitor jobs in the table; each row is a master task or chunk.  
7. Use the row controls (▶︎, ⏸, ⏹, ↻) to manage individual tasks.  
8. When finished, click **Clean Up** to remove completed/failed tasks.

## Render Status
- **Queued** – waiting for a free process slot.  
- **Running** – process started, PID recorded.  
- **Paused** – process suspended via Windows `NtSuspendProcess`.  
- **Failed / Crashed** – marked if heartbeat lost or non‑zero exit code.  
- **Done** – all frames completed; automatically removed when all children finish.  
- **Retried** – automatically re‑queued up to two times on failure.

## Advanced Controls
- **Auto‑Pause** when the global limit is reached; auto‑resume when slots free.  
- **Auto‑Retry** of failed tasks (max 2 attempts).  
- **Post‑render** actions executed once all jobs are truly finished.  
- Periodic UI refresh keeps the database in sync.

## Configuration
- Adjust **Max Concurrent** via the spin box; value persists across sessions.  
- Change **After Render** action via the combo box.

## Tips
- Press **Refresh** to keep the DB synchronized with external changes.  
- Pause large batches if you need to free resources for other work.  
- Use the **Clear Log** button to keep the console tidy. 


## Database Schema (`jobs` table)
| Column | Description |
|--------|-------------|
| `node_name` | Primary key; unique identifier for the job. |
| `parent_name` | Parent job name for chunk hierarchy. |
| `nuke_node` | Nuke node being rendered. |
| `script_path` | Full path to the script being executed. |
| `render_path` | Output path (e.g., image sequence). |
| `frame_range` | Frames to render. |
| `status` | Current status (`Queued`, `Running`, `Paused`, `Failed`, `Done`, `Crashed`). |
| `progress` | Percent completion (averaged over children). |
| `pid` | OS process ID of the Nuke instance. |
| `last_heartbeat` | Timestamp of last heartbeat from the process. |
| `remaining_time` | Estimated time left. |
| `frame_now` | Current frame being processed. |
| `continue_on_error` | Whether to continue on render error. |
| `missing_only` | Whether to render only missing frames. |
| `total_frames` | Total frames to be rendered. |
| `created_at` | Job creation timestamp. |
| `retry_count` | Number of retries attempted. |