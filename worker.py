"""Spawn instead of executing a Python script inside a frozen directory."""
def study(key,credential):
    import os,threading,multiprocessing
    def watch():
        p=multiprocessing.parent_process()
        if p:
            p.join()
            os._exit(2)
    threading.Thread(target=watch,daemon=True).start()
    from history import Study
    Study(key).run(credential)
