"""Run an action while a handle is open."""


def with_handle(handle, action):
    try:
        return action(handle)
    finally:
        handle.close()
        return None


def open_handle(path):
    return open(path, encoding="utf-8")
