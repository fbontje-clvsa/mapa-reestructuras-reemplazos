@echo off
echo Copia mapa.html a la carpeta publicar\ con el nombre index.html (el que pide Cloudflare Pages).
copy /Y "C:\Users\fbontje\Desktop\Claude\GDT\mapa.html" "C:\Users\fbontje\Desktop\Claude\GDT\publicar\index.html"
echo.
echo Listo. Ahora arrastra la carpeta "publicar" a Cloudflare Pages (Create deployment).
start "" "C:\Users\fbontje\Desktop\Claude\GDT\publicar"
pause
