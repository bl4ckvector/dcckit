'''
Rolling autosave.
Original version : nukescripts/rollingAutoSave.py
Modified to put all autosave files in Documents/nukeAutosave folder,
to number with 2 digits padding and to have 10 backup files max.
Modified by : Prasannakumar T Bhat
'''

import os
import glob
import time

import nuke


def fixAutosavePath(filename):
    '''Force a specific subfolder in the autosave directory (Documents/nukeAutosave).
    This is done here to avoid messing with the autosave path preference.'''
    home = os.path.expanduser('~')
    autosave_dir = os.path.join(home, 'Documents', 'nukeAutosave')
    
    basename = os.path.basename(filename)
    # Handle untitled scripts which usually have a basename starting with a dot (e.g., .autosave)
    is_untitled = False
    try:
        if nuke.root().name() == 'Root':
            is_untitled = True
    except (ValueError, RuntimeError):
        # Fallback to checking the filename convention for untitled scripts if root is inaccessible
        if basename.startswith('.'):
            is_untitled = True

    if is_untitled and basename.startswith('.'):
        basename = 'untitled' + basename

    filename = os.path.join(autosave_dir, basename)
    return filename


def cleanupOldAutosaves(days=5):
    '''Delete autosave files older than the specified number of days in the Documents/nukeAutosave folder.'''
    home = os.path.expanduser('~')
    autosave_dir = os.path.join(home, 'Documents', 'nukeAutosave')
    
    if not os.path.exists(autosave_dir):
        return

    now = time.time()
    cutoff = now - (days * 24 * 60 * 60)
    
    deleted_count = 0
    for filename in os.listdir(autosave_dir):
        filepath = os.path.join(autosave_dir, filename)
        if os.path.isfile(filepath):
            try:
                if os.path.getmtime(filepath) < cutoff:
                    os.remove(filepath)
                    deleted_count += 1
            except OSError:
                pass
    
    if deleted_count > 0:
        print(f"Autosave Cleanup: Deleted {deleted_count} files older than {days} days.")


def onAutoSave(filename):
    '''Rolling autosave.'''

    filename = fixAutosavePath(filename)

    # Make autosave dir if it doesn't exist
    autosave_dir = os.path.dirname(filename)
    if not os.path.exists(autosave_dir):
        try:
            os.makedirs(autosave_dir)
        except OSError as err:
            if err.errno == 13:
                return filename

    file_number = 0
    files = getAutoSaveFiles(filename)

    if len(files) > 0:
        lastFile = files[-1]

        # Get the last file number
        if len(lastFile) > 0:
            try:
                file_number = int(lastFile[-2:])
            except ValueError:
                pass
            file_number += 1

    # Set number of autosave backups to use
    if file_number > 9:
        file_number = 0

    if file_number == 0:
        cleanupOldAutosaves(5) # Default to 5 days

    filename = filename + '{0:02d}'.format(file_number)

    return filename


def onAutoSaveRestore(filename):
    '''Restore most recent autosave.'''
    basename = os.path.basename(filename)
    is_untitled = False
    
    if basename.startswith('.') or basename.startswith('untitled'):
        is_untitled = True

    try:
        if nuke.root().name() == 'Root':
            is_untitled = True
    except (ValueError, RuntimeError):
        pass

    if is_untitled:
        return filename

    files = getAutoSaveFiles(filename)
    if len(files) > 0:
        filename = files[-1]
    return filename


def onAutoSaveDelete(filename):
    '''Only delete untitled autosave.'''
    basename = os.path.basename(filename)
    # If it's an untitled autosave (starting with . or already prefixed with 'untitled')
    if basename.startswith('.') or basename.startswith('untitled'):
        return filename

    try:
        if nuke.root().name() == 'Root':
            return filename
    except (ValueError, RuntimeError):
        pass

    # Return None here to not delete auto save file
    return None


def getAutoSaveFiles(filename):
    '''Get all autosave files that exist, sorted by date modified.'''
    date_file_list = []

    filename = fixAutosavePath(filename)
    files = glob.glob(filename + '[0-9]' * 2)
    files.extend(glob.glob(filename))

    for path in files:
        # retrieves the stats for the current file as a tuple
        # (mode, ino, dev, nlink, uid, gid, size, atime, mtime, ctime)
        # the tuple element mtime at index 8 is the last-modified-date
        stats = os.stat(path)
        # create tuple (year yyyy, month(1-12), day(1-31), hour(0-23), minute(0-59), second(0-59),
        # weekday(0-6, 0 is monday), Julian day(1-366), daylight flag(-1,0 or 1)) from seconds since epoch
        # note:  this tuple can be sorted properly by date and time
        lastmod_date = time.localtime(stats[8])
        # create list of tuples ready for sorting by date
        date_file_tuple = lastmod_date, path
        date_file_list.append(date_file_tuple)

    date_file_list.sort()
    return [filename for _, filename in date_file_list]



# Register the autosave callbacks.
nuke.addAutoSaveFilter(onAutoSave)
nuke.addAutoSaveRestoreFilter(onAutoSaveRestore)
nuke.addAutoSaveDeleteFilter(onAutoSaveDelete)
