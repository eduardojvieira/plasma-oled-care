# EDID de prueba

Todos son EDID reales. Ninguno lleva un número de serie real: donde lo había, está sustituido por `01 02 03 04` o `SERIAL-000`, y las sumas de comprobación están recalculadas. Los EDID truncados y corruptos no están aquí: `displaytest.cpp` los genera a partir de estos.

| Archivo | Origen | Cambios |
|---|---|---|
| `oled-declared-atna60hu02.bin` | linuxhw/EDID, `Digital/Samsung/SDC421B/7FA5DFA24E6B` | Ninguno: no tenía número de serie |
| `oled-undeclared-atna60yv02.bin` | Leído de un portátil en el desarrollo de este proyecto | Ninguno: no tenía número de serie |
| `oled-undeclared-aw3423dw.bin` | linuxhw/EDID, `Digital/Dell/DELA1E4` | Serie del bloque base y de su descriptor |
| `lcd-declared-lq160r1jw02.bin` | linuxhw/EDID, `Digital/Sharp/SHP158E/4BBAF4AE8A5F` | Ninguno: no tenía número de serie |
| `lcd-undeclared-dell.bin` | linuxhw/EDID, `Digital/Dell/DEL4279/9AEB10DB48B8` | Serie del bloque base y de su descriptor |

[linuxhw/EDID](https://github.com/linuxhw/EDID) se publica con licencia CC-BY-4.0.
