#!/usr/bin/env python3
"""Arma index.html metiendo nucleo.js dentro de pagina.html (una sola página, sin servidor)."""
import os
d = os.path.dirname(os.path.abspath(__file__))
pag = open(os.path.join(d, "pagina.html"), encoding="utf-8").read()
nuc = open(os.path.join(d, "nucleo.js"), encoding="utf-8").read()
assert "/*NUCLEO*/" in pag
open(os.path.join(d, "index.html"), "w", encoding="utf-8").write(pag.replace("/*NUCLEO*/", nuc))
print("index.html listo")
