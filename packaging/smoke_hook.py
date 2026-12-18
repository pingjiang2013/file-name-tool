# PyInstaller runtime hook, run inside the built app before its own code. It does
# nothing unless APP_SMOKE_TEST names a file: then the app opens as usual, and a
# few seconds after its window starts it writes "ok" to that file and quits. An
# error before that writes "error" and the traceback instead. APP_SMOKE_CHECK may
# name a Python file to run inside the app just before it quits (app.toml's
# smoke_check), for the parts that starting the app does not reach. build_app.sh
# and build_exe.ps1 use this to check that the app they built really works.
import os

_result = os.environ.get("APP_SMOKE_TEST")
if _result:
    import sys
    import traceback

    def _finish(text: str, code: int) -> None:
        with open(_result, "w", encoding="utf-8") as out:
            out.write(text)
        os._exit(code)

    def _excepthook(kind, value, tb) -> None:
        _finish("error\n" + "".join(traceback.format_exception(kind, value, tb)), 1)

    sys.excepthook = _excepthook

    import tkinter

    _errors: list[str] = []

    def _report_callback_exception(self, kind, value, tb) -> None:
        _errors.append("".join(traceback.format_exception(kind, value, tb)))

    tkinter.Tk.report_callback_exception = _report_callback_exception
    _mainloop = tkinter.Misc.mainloop

    def _smoke_mainloop(self, n: int = 0) -> None:
        def done() -> None:
            check = os.environ.get("APP_SMOKE_CHECK")
            if check:
                try:
                    with open(check, encoding="utf-8") as source:
                        code = compile(source.read(), check, "exec")
                    exec(code, {"__name__": "__smoke_check__"})
                except BaseException:
                    _errors.append(traceback.format_exc())
            if _errors:
                _finish("error\n" + "\n".join(_errors), 1)
            _finish("ok\n", 0)

        self.after(int(float(os.environ.get("APP_SMOKE_SECONDS", "4")) * 1000), done)
        _mainloop(self, n)

    tkinter.Misc.mainloop = _smoke_mainloop
