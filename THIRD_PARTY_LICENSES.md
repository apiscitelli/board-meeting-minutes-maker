# Third-party software

Board Meeting Minutes Maker is free software under the GNU Affero General Public License, version 3
or later (see `LICENSE`). It uses the following open-source software, each under its own licence.

## Used by the app now

| Software | Licence | Website |
|---|---|---|
| Python | Python Software Foundation License 2.0 | https://www.python.org |
| Tcl/Tk (the window toolkit, via Python's tkinter) | Tcl/Tk License (BSD-style) | https://www.tcl.tk |
| python-docx (writes the Word file) | MIT | https://github.com/python-openxml/python-docx |
| lxml (used by python-docx) | BSD-3-Clause | https://lxml.de |
| typing_extensions (used by python-docx) | Python Software Foundation License 2.0 | https://github.com/python/typing_extensions |
| pypdf (reads PDF files) | BSD-3-Clause | https://github.com/py-pdf/pypdf |
| tkinterdnd2 0.7.0 (drag and drop onto the window) | MIT | https://github.com/Eliav2/tkinterdnd2 |
| PyWinRT 4.2.1 (winrt-runtime and Windows.* projections; Pin to Start) | MIT | https://github.com/pywinrt/pywinrt |
| TkDND 2.10.3 (the drag-and-drop library inside tkinterdnd2) | BSD-style (full text: `licenses/tkdnd-BSD-style.txt`) | https://github.com/petasis/tkdnd |
| llama.cpp `llama-server`, the built-in AI engine: release **b13304**, Windows x64 Vulkan and CPU builds (pinned by SHA-256 in `tools/fetch_engine.py`) | MIT (full text: `licenses/llama.cpp-MIT.txt`) | https://github.com/ggml-org/llama.cpp |
| LLVM OpenMP runtime (`libomp.dll`, part of the llama.cpp Windows builds) | Apache-2.0 with LLVM exception (`LICENSE-LLVM-OpenMP`, next to the engine) | https://openmp.llvm.org |
| PyInstaller bootloader (starts the packaged program) | GPL-2.0 with the PyInstaller bootloader exception, which allows it in programs under any licence | https://pyinstaller.org |
| Qwen3 4B language model (GGUF, Q4_K_M) | Apache-2.0 | Downloaded on first run from Qwen's official Hugging Face page, not shipped in the package. https://huggingface.co/Qwen/Qwen3-4B-GGUF |

This list is updated whenever a dependency is added or removed. The packaged app includes the
full licence texts in its `licenses` folder, next to the program.
