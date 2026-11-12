import itertools
import json
import math
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from gdt.asignador import Asignador
from gdt.mapa import armar_datos, color_para, renderizar
from gdt.zonas import grilla_dominio, poligonos_por_vendedor

RAIZ = Path(__file__).resolve().parents[1]


def _rgb(hexa):
    return tuple(int(hexa[i:i + 2], 16) for i in (1, 3, 5))


def test_color_para_estable_y_distinto():
    assert color_para(0) == color_para(0) and color_para(0) != color_para(1)
    assert color_para(3).startswith("#") and len(color_para(3)) == 7


def test_color_para_bien_separados_en_los_primeros_40():
    # 40 > el maximo de vendedores por sucursal: dentro de una sucursal ningun par debe
    # quedar visualmente parecido (distancia euclidea en RGB >= 12).
    colores = [color_para(i) for i in range(40)]
    assert len(set(colores)) == 40
    peor = min(math.dist(_rgb(a), _rgb(b)) for a, b in itertools.combinations(colores, 2))
    assert peor >= 12, f"par de colores demasiado parecido: distancia {peor:.1f}"


def _sin_literales(constante):
    """json.loads acepta NaN/Infinity por defecto; esto los convierte en error."""
    raise ValueError(f"literal no-JSON en los datos embebidos: {constante}")


def test_armar_y_renderizar(clientes_sinteticos, config, rubros):
    df = clientes_sinteticos.copy()
    df.loc[df.index[0], "tipo_cliente"] = None            # nulo -> debe salir como ""
    df.loc[df.index[1], "nombre"] = "BAR </script> S.A."  # no debe cortar el bloque de datos
    df["calle"] = ""
    df.loc[df.index[0], "calle"] = "AV SIEMPRE VIVA 742"
    df["kilos_12m"] = 0.0
    df.loc[df.index[0], "kilos_12m"] = 1234.56
    df["frec_visita"] = 0
    df.loc[df.index[0], "frec_visita"] = 3
    df["plaza_campana"] = "CAMPAÑA"
    df.loc[df.index[0], "plaza_campana"] = "PLAZA"
    df["supervisor"] = "BRUCE GABRIEL"
    df.loc[df.legajo == "0002", "supervisor"] = "MOLINA NESTOR"
    asg = Asignador(df, config, rubros)
    polis = poligonos_por_vendedor(df, config["eps_agrupamiento_m"])
    grilla = grilla_dominio(df, asg, 300)
    datos = armar_datos(df, polis, grilla, config, sin_coord={"0001": 3})
    assert datos["sucursales"] == ["Rosario"]
    assert set(datos["vendedores"]) == {"0001", "0002", "0009"}
    assert len(datos["clientes"]["Rosario"]) == 25
    assert datos["clientes"]["Rosario"][0][2] in datos["vendedores"]
    assert datos["clientes"]["Rosario"][0][4] == ""       # tipo_cliente nulo, nunca NaN
    assert datos["clientes"]["Rosario"][0][6] == "ROSARIO"  # ciudad, la usa el asignador del mapa
    assert datos["clientes"]["Rosario"][0][7] == "P0"                   # código de cliente
    assert datos["clientes"]["Rosario"][0][8] == "AV SIEMPRE VIVA 742"  # calle
    assert datos["clientes"]["Rosario"][0][9] == 1234.6     # kilos 12 meses, 1 decimal
    assert datos["clientes"]["Rosario"][0][10] == 3         # frecuencia de visita
    assert datos["clientes"]["Rosario"][0][11] == "PLAZA" and datos["clientes"]["Rosario"][1][11] == "CAMPAÑA"  # filtros
    assert {l: v["supervisor"] for l, v in datos["vendedores"].items()} == {
        "0001": "BRUCE GABRIEL", "0002": "MOLINA NESTOR", "0009": "BRUCE GABRIEL"}
    assert datos["clientes"]["Rosario"][1][9] == 0.0 and datos["clientes"]["Rosario"][1][10] == 0
    assert datos["clientes"]["Rosario"][1][8] == ""
    assert datos["sin_coord"] == {"0001": 3}
    assert armar_datos(df, polis, grilla, config)["sin_coord"] == {}
    colores = [v["color"] for v in datos["vendedores"].values()]
    assert len(set(colores)) == 3                        # un color distinto por vendedor
    html = renderizar(datos, RAIZ / "static" / "plantilla.html", RAIZ / "static" / "asignador.js",
                      RAIZ / "static" / "reemplazos.js", RAIZ / "static" / "filtros.js", RAIZ / "static" / "reestructura.js")
    assert "__DATOS__" not in html and "__ASIGNADOR_JS__" not in html and "__REEMPLAZOS_JS__" not in html
    assert "__FILTROS_JS__" not in html and "GDT_FILTROS" in html
    assert "__REESTRUCTURA_JS__" not in html and "GDT_REESTRUCTURA" in html
    assert "crearAsignador" in html and "calcularReemplazos" in html and "L.map" in html and "PLAZA UNO" in html
    linea = html.split("const DATOS = ", 1)[1].split(";\n", 1)[0]
    assert "</script>" not in linea and "<\\/script>" in linea   # el </ va escapado
    assert html.count("</script>") == 8                          # los 8 cierres de la plantilla
    assert "No se pudo cargar el mapa: hace falta conexión a internet" in html   # aviso sin Leaflet
    embebido = json.loads(linea, parse_constant=_sin_literales)  # estricto: sin NaN/Infinity
    assert embebido["clientes"]["Rosario"][1][5] == "BAR </script> S.A."


def test_plantilla_tiene_la_reestructura():
    plantilla = (RAIZ / "static" / "plantilla.html").read_text(encoding="utf-8")
    for q in ['id="t-reest"', 'data-panel="sec-reest"', 'id="sec-reest"', "function alternarReestructura("]:
        assert q in plantilla
    for q in ['id="reest-panel"', 'id="re-abrir"', 'id="re-cerrar"', 'id="t-capas"', 'id="sec-capas"']:
        assert q not in plantilla
    for id_ in ["re-area", "re-zona-btn", "re-area-panel", "re-zona-panel", "re-descargar", "re-cargar", "re-archivo",
                "re-resumen", "re-movs", "re-movs-lista", "re-movs-n", "re-descartar", "re-avisos"]:
        assert f'id="{id_}"' in plantilla
    for f in ["titularVigente", "indicadores", "contornos", "destinos", "paraGuardar", "desdeGuardado"]:
        assert f"RE.{f}(" in plantilla
    assert "gdt-reestructura:" in plantilla and "localStorage" in plantilla
    assert "<script>__REESTRUCTURA_JS__</script>" in plantilla
    llano = plantilla.replace("\r\n", "\n")
    i = llano.index("function activarPestana(")
    assert "alternarReestructura(" in llano[i:llano.index("\n  }\n", i)]


def test_capas_es_un_boton_flotante_con_tarjeta_e_iconos():
    plantilla = (RAIZ / "static" / "plantilla.html").read_text(encoding="utf-8")
    for q in ['id="capas-pop"', 'id="capas-abrir"', 'id="capas-cerrar"', "BotonCapas"]:
        assert q in plantilla
    for id_ in ["c-clientes", "c-grilla", "c-MINORISTA PLAZA", "c-MINORISTA CAMPA", "c-ESPECIAL", "c-HORECA"]:
        assert f'id="{id_}"' in plantilla
    i = plantilla.index('<div id="capas-pop"')
    pop = plantilla[i:plantilla.index('<aside id="leyenda"', i)]
    assert pop.count("<svg") >= 6 and pop.count('title="') >= 6


def test_plantilla_tiene_la_leyenda_achicable_y_movible():
    plantilla = (RAIZ / "static" / "plantilla.html").read_text(encoding="utf-8")
    for q in ['id="ley-min"', "minimizada", "setPointerCapture", "gdt-leyenda"]:
        assert q in plantilla


def test_refrescar_no_guarda_y_los_cambios_si():
    """Cargar o cambiar de sucursal no puede borrar lo guardado: solo guardan los cambios reales."""
    plantilla = (RAIZ / "static" / "plantilla.html").read_text(encoding="utf-8").replace("\r\n", "\n")
    def cuerpo(nombre):
        i = plantilla.index(f"function {nombre}(")
        return plantilla[i:plantilla.index("\n  }\n", i)]
    assert "guardarEscenario(" not in cuerpo("refrescarReestructura")
    assert "guardarEscenario(" in cuerpo("moverA") and "guardarEscenario(" in cuerpo("restaurarEscenario")


@pytest.mark.skipif(not shutil.which("node"), reason="requiere node")
def test_script_de_la_plantilla_es_js_valido(tmp_path):
    """Chequeo de sintaxis del script principal (el último <script>) sin abrir un navegador."""
    plantilla = (RAIZ / "static" / "plantilla.html").read_text(encoding="utf-8")
    bloques = re.findall(r"<script>(.*?)</script>", plantilla, flags=re.S)
    (tmp_path / "principal.js").write_text(bloques[-1], encoding="utf-8")
    subprocess.run(["node", "--check", str(tmp_path / "principal.js")], check=True)


def test_plantilla_tiene_la_seccion_de_reemplazos():
    plantilla = (RAIZ / "static" / "plantilla.html").read_text(encoding="utf-8")
    for id_ in ["reemp", "r-buscar", "r-lista", "r-tope", "r-calcular", "r-descargar", "r-resumen"]:
        assert f'id="{id_}"' in plantilla
    assert "GDT_REEMPLAZOS.calcularReemplazos" in plantilla and "GDT_REEMPLAZOS.filasCSV" in plantilla
    assert "GDT_REEMPLAZOS.aplicarCambioManual" in plantilla and "bubblingMouseEvents: false" in plantilla
    assert "cambios manuales" in plantilla and "kg/12m" in plantilla
    assert "GDT_PRUEBAS" in plantilla
    inicio = plantilla.index('getElementById("r-calcular").addEventListener')
    fin = plantilla.index("leerTope()", inicio)
    assert "puedeDescartar()" in plantilla[inicio:fin]   # Calcular con cambios manuales pendientes pide confirmar


def test_plantilla_tiene_la_estetica_la_virginia():
    plantilla = (RAIZ / "static" / "plantilla.html").read_text(encoding="utf-8")
    assert "--navy: #0D1F6B" in plantilla and "--amarillo: #FFD400" in plantilla     # paleta de la marca
    assert "#2563eb" not in plantilla.lower() and "#c8102e" not in plantilla.lower()  # ni azul genérico ni rojo
    assert 'alt="La Virginia"' in plantilla and "data:image/png;base64," in plantilla  # logo incrustado
    for id_ in ["cabecera", "r-elegidos", "leyenda-lista", "capas-pop", "sec-simular"]:
        assert f'id="{id_}"' in plantilla
    assert 'position: "topright"' in plantilla                 # el zoom no queda debajo del panel
    assert "propio" in plantilla and "queda" in plantilla and "pct_kilos" in plantilla   # resumen por reemplazante


def test_zonas_y_clientes_comparten_lienzo_con_los_clientes_arriba():
    """Con dos lienzos (canvas) superpuestos el de arriba se queda con el mouse: el de las zonas tapaba a los
    clientes y ni el tooltip ni el popup de un cliente abrían. Un solo lienzo, zonas primero, clientes después."""
    plantilla = (RAIZ / "static" / "plantilla.html").read_text(encoding="utf-8")
    assert "L.geoJSON(p.geometry, { renderer: lienzo" in plantilla
    zonas = plantilla.index("for (const p of (DATOS.poligonos[suc] || []))")
    grilla = plantilla.index("for (const g of (DATOS.grilla[suc] || []))")
    clientes = plantilla.index("L.circleMarker([c[0], c[1]]")
    assert zonas < clientes and grilla < clientes


def test_plantilla_tooltip_candidatos_y_tamano_por_venta():
    plantilla = (RAIZ / "static" / "plantilla.html").read_text(encoding="utf-8")
    assert "function tooltipCliente" in plantilla and "frec. visita" in plantilla      # hover con kilos y titular
    assert 'class="cand' in plantilla and "sel.add(new Option(`${c.vendedor}" not in plantilla   # lista clicable, no desplegable
    assert "function radioDe" in plantilla or "radioDe = " in plantilla               # radio por kilos
    assert "radius: 3," not in plantilla and "radius: 5," not in plantilla


def test_plantilla_tiene_el_pool_de_reemplazantes():
    plantilla = (RAIZ / "static" / "plantilla.html").read_text(encoding="utf-8")
    for id_ in ["r-pool", "r-pool-lista", "r-pool-buscar", "r-pool-todos", "r-pool-ninguno", "r-pool-n"]:
        assert f'id="{id_}"' in plantilla
    assert "reemplazantes: habilitados(" in plantilla          # Calcular pasa el pool al cálculo
    assert "Excluir" in plantilla and "function excluir" in plantilla   # atajo en la tarjeta del reemplazante


def test_plantilla_tiene_la_barra_de_filtros():
    plantilla = (RAIZ / "static" / "plantilla.html").read_text(encoding="utf-8")
    for id_ in ["filtros", "f-pastillas", "f-estado", "f-pop", "f-limpiar"]:
        assert f'id="{id_}"' in plantilla
    for dimension in ["tipoVend", "supervisor", "plazaCampa", "tipoCliente", "ciudad", "frec"]:
        assert f'k: "{dimension}"' in plantilla
    # Los filtros de vendedor apagan también zonas y grilla; los de cliente solo los puntos.
    assert plantilla.count("F.vendedorPasa(filtros") >= 3 and "F.clientePasa(filtros, c, v)" in plantilla
    assert 'aria-expanded' in plantilla and 'role="status"' in plantilla      # accesible: estado anunciado
    assert "Escape" in plantilla                                              # se cierra con Esc
    assert 'F.limpiar(filtros, ["supervisor", "ciudad"])' in plantilla         # propios de cada sucursal


def test_panel_tiene_pestanas_y_los_botones_de_reemplazos_quedan_fijos():
    plantilla = (RAIZ / "static" / "plantilla.html").read_text(encoding="utf-8")
    for id_ in ["tabs", "t-reemp", "t-reest", "t-simular"]:
        assert f'id="{id_}"' in plantilla
    assert 'role="tablist"' in plantilla and 'role="tabpanel"' in plantilla and "ArrowRight" in plantilla
    assert "#reemp .acciones { position: sticky" in plantilla


def test_plantilla_tiene_los_criterios_de_reparto():
    plantilla = (RAIZ / "static" / "plantilla.html").read_text(encoding="utf-8")
    for id_ in ["r-criterio", "r-medida", "r-medida-campo", "r-radio", "r-radio-campo", "r-criterio-ayuda"]:
        assert f'id="{id_}"' in plantilla
    for v in ["cercania", "parejo_clientes", "parejo_kilos", "parejo_visitas", "mismo_pct", "nivelar"]:
        assert f'<option value="{v}"' in plantilla
    inicio = plantilla.index('getElementById("r-calcular").addEventListener')
    fin = plantilla.index("calcularReemplazos(", inicio)
    assert "leerCriterio()" in plantilla[inicio:fin]
    assert "reemp.criterio.etiqueta" in plantilla


def test_reestructura_tiene_area_zona_y_csv():
    plantilla = (RAIZ / "static" / "plantilla.html").read_text(encoding="utf-8")
    for id_ in ["re-area", "re-area-panel", "re-zona-btn", "re-zona-panel", "re-zona-buscar", "re-zona-lista",
                "re-zona-dest", "re-zona-mover", "re-descargar", "re-cargar", "re-archivo"]:
        assert f'id="{id_}"' in plantilla
    for f in ["puntoEnPoligono", "escenarioCSV", "leerEscenarioCSV", "nombreArchivo", "aplicar"]:
        assert f"RE.{f}(" in plantilla
    assert "doubleClickZoom.disable()" in plantilla and "descargarTexto(" in plantilla


def test_area_usa_el_lienzo_y_empezar_cierra_la_zona():
    import re
    plantilla = (RAIZ / "static" / "plantilla.html").read_text(encoding="utf-8")
    llamadas = [m.group(0) for m in re.finditer(r"L\.(?:polyline|polygon)\(.*?\}\)", plantilla, re.S)
                if 'dashArray: "6 4"' in m.group(0)]
    assert len(llamadas) >= 2
    for ll in llamadas:
        assert "renderer: lienzo" in ll
    ini = plantilla.index("function empezarArea")
    assert "cerrarZona()" in plantilla[ini:plantilla.index("function agregarVertice", ini)]


def _datos_con_planes(df, config, **kw):
    polis = poligonos_por_vendedor(df, config["eps_agrupamiento_m"])
    return armar_datos(df, polis, [], config, **kw)


def test_armar_datos_suma_dias_e_intervalo_del_plan(clientes_sinteticos, config):
    import pandas as pd
    df = clientes_sinteticos.copy()
    df["cliente"] = [f"{i:010d}" for i in range(len(df))]    # códigos con ceros
    planes = pd.DataFrame({"cliente": [df.cliente[0], df.cliente[1]], "dias": ["1;4", "3"], "intervalo": [2, 0]})
    info = {"fuente": "bigquery", "fecha": "2026-11-12"}
    datos = _datos_con_planes(df, config, planes=planes, planes_info=info)
    fila = {c[7]: c for c in datos["clientes"]["Rosario"]}
    assert fila[df.cliente[0]][12:] == [[1, 4], 2]
    assert fila[df.cliente[1]][12:] == [[3], 0]
    assert fila[df.cliente[2]][12:] == [[], 0]               # sin plan
    assert datos["planes_info"] == info
    sin = _datos_con_planes(df, config)
    assert sin["planes_info"] == {"fuente": "sin datos", "fecha": ""} and sin["clientes"]["Rosario"][0][12:] == [[], 0]


def test_armar_datos_trae_los_directos_por_sucursal(clientes_sinteticos, config):
    import pandas as pd
    zonas = pd.DataFrame([
        dict(nombre_zona="Z1", zona="1", legajo="0000090200", vendedor="DIRECTO Rosario", tipo="DIRECTO", sucursal="Rosario"),
        dict(nombre_zona="Z2", zona="2", legajo="0000090200", vendedor="DIRECTO Rosario", tipo="DIRECTO", sucursal="Rosario"),
        dict(nombre_zona="Z3", zona="3", legajo="0000090100", vendedor="DIRECTO BA 1", tipo="DIRECTO", sucursal="Buenos Aires"),
        dict(nombre_zona="Z4", zona="4", legajo="0000090099", vendedor="DIRECTO BA 2", tipo="DIRECTO", sucursal="Buenos Aires"),
        dict(nombre_zona="Z5", zona="5", legajo="0000000001", vendedor="PLAZA UNO", tipo="MINORISTA PLAZA", sucursal="Rosario")])
    datos = _datos_con_planes(clientes_sinteticos, config, zonas=zonas)
    assert datos["directos"] == {"Rosario": [dict(legajo="0000090200", nombre="DIRECTO Rosario")],
                                 "Buenos Aires": [dict(legajo="0000090099", nombre="DIRECTO BA 2"),
                                                  dict(legajo="0000090100", nombre="DIRECTO BA 1")]}
    assert _datos_con_planes(clientes_sinteticos, config)["directos"] == {}


def test_generar_mapa_sin_planes_no_toca_bigquery(tmp_path, clientes_sinteticos, config, rubros, monkeypatch):
    import generar_mapa as mod
    monkeypatch.setattr(mod, "cargar_clientes", lambda c, z: (clientes_sinteticos, clientes_sinteticos.iloc[0:0]))
    monkeypatch.setattr(mod, "cargar_config", lambda p: config)
    monkeypatch.setattr(mod, "cargar_rubros", lambda p: rubros)
    monkeypatch.setattr(mod, "cargar_zonas", lambda p: None)
    monkeypatch.setattr(mod, "contar_sin_coordenadas", lambda d, z: {})
    monkeypatch.setattr(mod, "cargar_planes", lambda *a, **k: pytest.fail("no debía consultar los planes"))
    monkeypatch.setattr(mod, "open", lambda *a, **k: iter(["h", "1"] * 1), raising=False)
    salida = tmp_path / "mapa.html"
    assert mod.main(["--sin-planes", "--sin-grilla", "--salida", str(salida)]) == 0
    linea = salida.read_text(encoding="utf-8").split("const DATOS = ", 1)[1].split(";\n", 1)[0]
    assert json.loads(linea)["planes_info"] == {"fuente": "sin datos", "fecha": ""}


def test_plantilla_muestra_el_plan_de_visitas():
    plantilla = (RAIZ / "static" / "plantilla.html").read_text(encoding="utf-8")
    assert 'id="r-plan-info"' in plantilla and "DATOS.planes_info" in plantilla
    assert "c[12] || []" in plantilla and "c[13] || 0" in plantilla       # posiciones 12 y 13: dias e intervalo
    assert "Plan de visitas: sin datos" in plantilla and "function" in plantilla and "planTxt(" in plantilla


def test_plantilla_tiene_el_criterio_2_con_margen():
    plantilla = (RAIZ / "static" / "plantilla.html").read_text(encoding="utf-8")
    for id_ in ["r-criterio2", "r-criterio2-campo", "r-margen", "r-margen-campo"]:
        assert f'id="{id_}"' in plantilla
    assert 'const CAMPOS_CRITERIO = ["r-criterio", "r-medida", "r-radio", "r-criterio2", "r-margen"]' in plantilla
    assert "Criterio 2 (desempate)" in plantilla and "Margen de empate (%)" in plantilla
    assert "criterio2, margen_pct" in plantilla


def test_plantilla_tiene_ruta_pareja_por_dia():
    plantilla = (RAIZ / "static" / "plantilla.html").read_text(encoding="utf-8")
    assert plantilla.count('<option value="ruta_dia">Ruta pareja por día</option>') == 2   # criterio 1 y criterio 2
    assert "const sinPlanes" in plantilla and "function rutaPorDia(" in plantilla and "Ruta por día:" in plantilla
    assert "No hay datos del plan de visitas" in plantilla
