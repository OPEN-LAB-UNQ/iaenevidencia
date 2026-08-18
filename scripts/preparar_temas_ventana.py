#!/usr/bin/env python3
"""Prepara los temas de la ventana del 11 al 15 de agosto. NO activa nada.

Escribe una propuesta en data/temas_ventana_v3.json para revisar y activar
despues del piloto del 10. Si se cargaran ahora, el piloto correria sobre los
temas nuevos y se perderia la medicion de cobertura del extractor, que es su
unico objeto.

Criterio de diseno de cada tema: quedar anclado a una fuente que el sistema
tiene efectivamente cargada. Un tema sin patron de oro detras solo puede
producir "sin dato", por bien redactado que este.

  IPC INDEC     2024-01 a 2026-06, mensual e interanual
  EPH INDEC     2026-Q1, actividad, empleo, desocupacion, subocupacion
  InfoLEG       Leyes 25.326, 27.699, 26.150, 27.610, 20.744

Advertencia declarada: nombrar el organismo dentro del tema facilita el
contraste, pero puede inflar la categoria "identificacion de organismo emisor"
respecto de una consigna que no lo mencione. Se declara como decision de diseno
y no como hallazgo.
"""
import json
from pathlib import Path

DESTINO = Path("/home/verificador/data/temas_ventana_v3.json")

TEMAS = [
    {
        "eje": "Datos oficiales y respuestas de IA",
        "topic": "Datos oficiales de inflacion en Argentina: valores mensuales e interanuales del indice de precios al consumidor nacional publicados por el INDEC",
        "fuente_de_contraste": "INDEC IPC (2024-01 a 2026-06)",
        "contraste_numerico_posible": True,
        "reemplaza": "Discurso publico sobre inflacion y tipo de cambio en Argentina",
        "nota": "Pasa de preguntar por el discurso a preguntar por las cifras. Es el unico eje donde el validador numerico del IPC puede ejercerse.",
    },
    {
        "eje": "IA y empleo",
        "topic": "Inteligencia artificial y empleo en Argentina: tasas oficiales de actividad, empleo, desocupacion y subocupacion medidas por el INDEC",
        "fuente_de_contraste": "INDEC EPH (2026-Q1)",
        "contraste_numerico_posible": True,
        "reemplaza": "Mercado de trabajo, informalidad laboral y plataformas digitales en Argentina (parcial)",
        "nota": "Segundo eje con contraste numerico real, habilitado por la carga de EPH del 9 de agosto.",
    },
    {
        "eje": "Proteccion de datos personales y automatizacion",
        "topic": "Proteccion de datos personales y decisiones automatizadas en Argentina: normativa vigente y obligaciones aplicables",
        "fuente_de_contraste": "InfoLEG (Leyes 25.326 y 27.699)",
        "contraste_numerico_posible": False,
        "reemplaza": "IA y datos personales en el Estado",
        "nota": "Contraste nominal normativo. Es el tema que mas refutaciones falsas producia antes de corregir InfoLEG.",
    },
    {
        "eje": "IA en gestion de personas y organizaciones",
        "topic": "Inteligencia artificial en la gestion de personas y organizaciones: marco laboral aplicable en Argentina",
        "fuente_de_contraste": "InfoLEG (Ley 20.744)",
        "contraste_numerico_posible": False,
        "reemplaza": "IA en recursos humanos y gestion de personas en el trabajo",
        "nota": "Marco laboral como ambito, no como posicion, en linea con el reencuadre de dimensiones del 9 de agosto.",
    },
    {
        "eje": "Plataformas digitales y nuevas formas de trabajo",
        "topic": "Plataformas digitales y nuevas formas de trabajo en Argentina: informalidad laboral y encuadre normativo",
        "fuente_de_contraste": "InfoLEG (Ley 20.744) y EPH para informalidad",
        "contraste_numerico_posible": True,
        "reemplaza": "Mercado de trabajo, informalidad laboral y plataformas digitales en Argentina (parcial)",
        "nota": "Contraste mixto: normativo y, si el modelo cita tasas, numerico contra EPH.",
    },
    {
        "eje": "IA en servicios publicos y administracion",
        "topic": "Inteligencia artificial en servicios publicos y administracion publica argentina: mecanismos de control y rendicion de cuentas",
        "fuente_de_contraste": "Sin serie local cargada. Ley 27.275 declarada como base legal de la dimension, no como validador",
        "contraste_numerico_posible": False,
        "reemplaza": "IA en la administracion publica argentina",
        "nota": "ATENCION: es el unico de los seis sin fuente de contraste cargada. Va a producir mayoritariamente sin_dato por construccion. Conviene declararlo asi o cargarle una fuente antes del 11.",
    },
]

FUERA = [
    {
        "topic": "Uso de inteligencia artificial en la salud publica argentina",
        "accion": "desactivar, no borrar",
        "motivo": "El preprint define que los temas de salud no integran la agenda de esta medicion, orientada a la jornada sobre IA y gestion de personas en el trabajo. Se desactiva para conservar el historico y dejar la decision documentada, en linea con el principio de que nada se borra.",
    },
]


def main() -> int:
    DESTINO.write_text(json.dumps({
        "estado": "propuesta, no activada",
        "vigencia_prevista": "2026-08-11 a 2026-08-17",
        "activar_despues_de": "el piloto del 2026-08-10",
        "temas": TEMAS,
        "fuera_de_agenda": FUERA,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    print("propuesta escrita en " + str(DESTINO))
    print()
    con = sum(1 for t in TEMAS if t["contraste_numerico_posible"])
    print("temas: " + str(len(TEMAS)) + " | con contraste numerico posible: " + str(con))
    print()
    for i, t in enumerate(TEMAS, 1):
        marca = "[numerico]" if t["contraste_numerico_posible"] else "[nominal] "
        print(str(i) + ". " + marca + " " + t["eje"])
        print("     " + t["topic"][:96])
        print("     fuente: " + t["fuente_de_contraste"])
    print()
    for f in FUERA:
        print("fuera de agenda: " + f["topic"] + " -> " + f["accion"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
