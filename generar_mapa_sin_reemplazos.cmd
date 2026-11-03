@echo off
echo Generando mapa_sin_reemplazos.html (version original, sin reemplazos, con grilla de dominio).
echo Tarda entre 5 y 20 minutos. No cierres esta ventana.
cd /d "C:\Users\fbontje\Desktop\Claude\GDT_original"
python -u generar_mapa.py --clientes "C:\Users\fbontje\Desktop\Claude\GDT\base_clientes.csv" --zonas "C:\Users\fbontje\Desktop\Claude\GDT\zonas_vendedores.csv" --salida "C:\Users\fbontje\Desktop\Claude\GDT\mapa_sin_reemplazos.html"
echo.
if exist "C:\Users\fbontje\Desktop\Claude\GDT\mapa_sin_reemplazos.html" (echo Listo: se abre el mapa. & start "" "C:\Users\fbontje\Desktop\Claude\GDT\mapa_sin_reemplazos.html") else (echo No se pudo generar el mapa.)
pause
