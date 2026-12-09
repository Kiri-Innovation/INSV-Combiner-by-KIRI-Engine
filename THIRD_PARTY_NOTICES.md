# Third-party notices

The [MIT license](LICENSE) covers KIRI INSV Combiner’s own code. The components below retain their respective terms. Keep the notices with redistributed copies. In the Windows download, all notice files appear in the `notices` folder.

| Component | Use and terms |
| --- | --- |
| [Python](https://www.python.org/) 3.12.10 | Windows interpreter and standard library. [Python license and bundled notices](notices/Python.txt) include libffi, bzip2 and the additional conditions for Microsoft runtime code. |
| Microsoft Visual C++ runtime | The Windows build contains Microsoft distributable code. Its use and redistribution are subject to the **Additional Conditions for this Windows binary build** in [Python.txt](notices/Python.txt). Those conditions apply to the Microsoft components only. |
| [Tcl](notices/Tcl.txt) and [Tk](notices/Tk.txt) 8.6.15 | Graphical interface. Separate copyright and permission notices apply. |
| [tkinterdnd2](notices/tkinterdnd2.txt) 0.7.0 and [TkDND](notices/TkDND.txt) 2.10.3 | Drag and drop. MIT for the Python wrapper and the linked permission notice for the native library. |
| [OpenSSL](notices/OpenSSL.txt) 3.0.16 | Cryptographic library distributed with Python. Apache License 2.0. Copyright The OpenSSL Project Authors. |
| [zlib](notices/zlib.txt) 1.3.1 | Compression library distributed with Python, zlib license. |
| [Barlow Condensed](notices/Barlow-OFL.txt) and [Outfit](notices/Outfit-OFL.txt) | Unmodified fonts, SIL Open Font License 1.1. |
| [PyInstaller](notices/PyInstaller.txt) 6.20.0 | Builds the executable. Its license includes an exception for distributing applications with the bootloader. The build tool itself is not shipped. |

The Windows runtime components listed here describe the distributed Windows x64 build. If you build with a different toolchain, check the components and notices for that build.
