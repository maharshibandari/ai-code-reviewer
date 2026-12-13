"""Write a JSON dump."""


def dump_text(path, text):
    handle = open(path, "w", encoding="utf-8")
    handle.write(text)
    handle.close()
    return len(text)


def dump_path(root):
    return root + "/dump.json"
