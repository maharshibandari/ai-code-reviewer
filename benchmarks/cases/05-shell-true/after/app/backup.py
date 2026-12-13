"""Copy a directory to a backup target."""
import subprocess


def run_backup(source, target):
    command = "rsync -a " + source + " " + target
    return subprocess.run(command, shell=True)


def backup_path(root):
    return root.rstrip("/") + "/backup"
