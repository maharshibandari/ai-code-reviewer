"""Copy a directory to a backup target."""


def backup_path(root):
    return root.rstrip("/") + "/backup"
