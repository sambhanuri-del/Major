"""Open this file in VS Code and press Run Python File."""
import os
import sys
import webbrowser

from streamlit_ui import launch


def main():
    # VS Code may select any Python interpreter. Use the project's own
    # environments for both services, regardless of the working directory.
    frontend = launch.UI / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    for python in (frontend, launch.PYTHON):
        if not python.is_file():
            sys.exit(f"Missing {python}. Follow the setup steps in README.md.")
    return launch.main(frontend, open_browser=webbrowser.open)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, OSError) as error:
        sys.exit(str(error))
