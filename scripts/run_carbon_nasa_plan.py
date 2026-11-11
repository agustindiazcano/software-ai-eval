import os
import sys
from datetime import datetime
from google import genai
from google.genai import types

os.environ["GOOGLE_CLOUD_PROJECT"] = "project-e0ad10c9-0b2f-4dc0-ac6"
os.environ["GOOGLE_CLOUD_LOCATION"] = "global"

PROMPT = """
Actúa como Investigador Principal en Sistemas Aeroespaciales de NASA JPL, Especialista en Robótica y Bioastronáutica, y Jurado Ejecutivo Senior del NASA International Space Apps Challenge.

El usuario está compitiendo en el NASA International Space Apps Challenge 2026 ("The Next Frontier"), participando desde una sede local en Argentina (con vinculación a CONAE y universidades locales). El objetivo no es participar ni hacer un prototipo promedio: el objetivo es diseñar una solución que califique en el Top Percentil 1% Global (Global Nominee -> Global Finalist -> Global Winner).

A continuación se detalla todo el análisis preliminar, contexto, datasets, retos oficiales y propuesta arquitectónica recopilada para el proyecto:

=== CONTEXTO Y PROPUESTA PRELIMINAR ===
Reto Primario Seleccionado: "Interplanetary Survival Guide: Martian Map"
Reto Secundario Acoplado Transversalmente: "Create Health Monitoring Software for Astronauts on Space Missions"
Estrategia de Doble Reto: La plataforma de Space Apps exige registrarse bajo 1 reto oficial, pero los términos legales permiten abordar múltiples statements y los 10 premios globales (Best Use of Science, Best Use of Data, Best Mission Concept, Best Use of Technology, Galactic Impact, etc.) se eligen transversalmente. Se inscribe bajo Martian Map o Health Monitoring pero el sistema resuelve ambos sinérgicamente.

Concepto de Proyecto:
AEGIS-MARS: Autonomous Martian EVA Survival, Cooperative Multi-Robot Rescue & Bioastronautics Digital Twin.
Un sistema táctico hiper-local 3D en WebGL/Three.js a 60 FPS, controlado por voz bidireccional y teclado/mouse (WASD en primera persona en el terreno marciano), alimentado por datos satelitales crudos reales de la NASA (WMTS de trek.nasa.gov sin mocks), modelos físicos deterministas de fluidos/balística/ergonomía/radiación, un enjambre de 6 agentes en paralelo (con $1.500 USD de presupuesto para modelos de baja latencia como DeepSeek V4 Flash / Adaptation Labs), y orquestación robótica cooperativa inspirada en JPL CADRE (Astronauta EVA + Dron Hexacóptero Sky-Crane + Rover Presurizado 6x6 con taladro geológico Boxwork + Satélite Gradiómetro Cuántico).

Puntos Críticos de la Propuesta a Evaluar y Formalizar:
1. Ingesta Satelital Real NASA (Cero Mocks):
   - MGS MOLA DEM (elevación y pendientes).
   - MRO CTX / HiRISE (óptica de alta resolución).
   - Mars Odyssey THEMIS Nighttime Infrared (inercia térmica para detectar trampas de polvo <100 TIU vs roca firme >400 TIU).
   - MSL Curiosity RAD (dosimetría de fondo 0.32 uSv/h y eventos solares SPE >6000 uSv/h) y REMS (presión 700-900 Pa, viento, temperatura).
   - MRO CRISM (mineralogía de sulfatos hidratados en Boxwork de Monte Sharp / Cráter Gale).
   - NASA-STD-3001 y NASA OSDR (parámetros médicos).

2. Rigor Físico y Matemático Determinista:
   - Ecuación metabólica de Pandolf adaptada a gravedad marciana (g = 3.711 m/s^2) y coeficiente de terreno THEMIS eta.
   - Reología sanguínea no-newtoniana de Casson/Quemada: viscosidad aparente (mu_app en cP) y densidad (rho_blood) en función del hematocrito y deshidratación por sublimación LCVG.
   - Flujo compresible estrangulado (Choked Orifice Flow) ante micro-perforación del traje xEMU hacia el vacío marciano, con cálculo exacto del tiempo al Límite de Armstrong (0.9 psi / 6.25 kPa).
   - Balística suborbital de cápsula de oxígeno (Drop Pod) lanzada desde el Hábitat con arrastre aerodinámico y desvío por cizalladura de viento marciano.
   - Factor de Visión del Cielo (Sky View Factor Omega) por raycasting hemisférico contra el DEM de MOLA para blindaje topográfico de radiación en cañones.
   - Formulación de optimización combinatoria multi-vehículo formulada como problema QUBO resuelto por simulación de circuito cuántico QAOA de 12-16 qubits.

3. Orquestación Multi-Robot (JPL CADRE / Moon-to-Mars):
   - Dron helicóptero (sucesor de Ingenuity): relay óptico para superar oclusión de cañones, escaneo LiDAR verde, y malacate/sky-crane para remolcar la cápsula de soporte vital desviada por viento.
   - Rover 6x6 presurizado: navegación por roca firme (evitando trampas de arena THEMIS), taladro LIBS/percutor para muestras de sulfato en Boxwork (añadiendo masa al inventario), y remolque/extracción del astronauta.
   - Astronauta: controlable en primera persona (WASD + salto gravitatorio marciano + sprint metabólico), visión túnel por hipercapnia si PiCO2 > 6 mmHg.
   - Satélite orbital: detección de tormentas de polvo haboob e imágenes multiespectrales.

4. Interfaz de Voz Bidireccional y "Circo Visual" para el Jurado:
   - Web Speech API con reconocimiento continuo o Push-to-Talk en español e inglés.
   - Síntesis de voz con Quindar Tones (2525 Hz / 2475 Hz) y timbre NASA/militar.
   - Botonera de 6 comandos tácticos de 1-clic para jueces sin micrófono.
   - Demostración cinemática en vivo en los primeros 10-15 segundos: impacto visual absoluto (Three.js, shaders GLSL, 20.000 partículas de tormenta de polvo, rayos láser de enlace, cámaras POV conmutables).

5. Contexto Estratégico Argentina:
   - Sede local con jurado técnico de CONAE y universidades.
   - Interoperabilidad y sinergia espacial (mostrar rigor de ingeniería que destaque tanto a nivel nacional como frente al comité global de la NASA).

=== TU MISIÓN ===
Genera un DOCUMENTO TÉCNICO MAESTRO Y PLAN DE VICTORIA TOP 1% ("AEGIS-MARS: MASTER TECHNICAL ARCHITECTURE & TOP 1% GLOBAL WINNER BLUEPRINT").

El documento debe ser exhaustivo, formal, implacablemente técnico y estructurado con rigor de publicación científica / propuesta de misión JPL. Debe estructurarse en las siguientes secciones obligatorias:

1. RESUMEN EJECUTIVO Y PROPUESTA DE VALOR TOP 1% (THE NEXT FRONTIER 2026)
   - Definición del sistema, tesis de victoria y diferenciador radical frente al 99% de proyectos.
   - Mapeo directo contra la rúbrica oficial de 5 pilares de Space Apps: Impact, Creativity, Validity, Relevance, Presentation.
   - Justificación y blindaje legal/técnico de la estrategia de doble reto (Martian Map + Astronaut Health).

2. INGENIERÍA INVERSA DE GANADORES GLOBALES (PATRONES HISTÓRICOS Y TRAMPAS DE JURADO)
   - Análisis de por qué ganan proyectos en categorías Intermediate sobre Advanced.
   - Desglose de fallas fatales del 99% (toy apps, dashboards Streamlit aburridos, wrappers de LLMs sin física, mocks estáticos).
   - El embudo de 3 fases: Jurado Local (Argentina/CONAE) -> Triaje de Especialistas NASA -> Comité Ejecutivo de Selección Global.
   - La regla de oro de los 15 segundos: cómo capturar la decisión del juez antes de que mire el código.

3. ARQUITECTURA GENERAL DEL SISTEMA Y PIPELINE DE DATOS REALES DE LA NASA
   - Diagrama de flujo de datos extremo a extremo (Mermaid o ASCII estructurado).
   - Especificación detallada de endpoints WMTS reales de NASA Solar System Treks (MOLA, HiRISE, THEMIS, CRISM), PDS Geosciences, Curiosity REMS/RAD y NASA OSDR.
   - Estrategia de ingestión cliente-servidor: CORS proxying, tiling WMTS, client-side caching (IndexedDB) y buffers de respaldo deterministas para garantizar 60 FPS sin fallos de red.

4. MODELADO FÍSICO Y MATEMÁTICO DETERMINISTA (CERO HUMO, 100% CIENCIA REAL)
   - Especifica las ecuaciones completas con variables, unidades SI, constantes físicas y algoritmos de solución:
     a) Ecuación Metabólica de Pandolf modificada para Marte (g = 3.711 m/s^2, pendiente theta, masa m_suit + m_rock, coeficiente THEMIS eta).
     b) Reología Sanguínea No-Newtoniana de Casson/Quemada (viscosidad aparente mu_app vs hematocrito Hct y deshidratación) y hemodinámica de microgravedad.
     c) Dinámica de Micro-Perforación de Traje xEMU: Flujo compresible estrangulado (Choked Orifice) hacia vacío marciano y cuenta regresiva al Límite de Armstrong (6.25 kPa / 37 °C).
     d) Balística Suborbital del Drop Pod de O2: Trayectoria parabólica con arrastre atmosférico marciano (rho = 0.020 kg/m^3) y deriva por cizalladura de viento lateral (Wind Shear Drift).
     e) Factor de Visión del Cielo (Sky View Factor Omega): Raycasting hemisférico de 16 rayos contra el DEM 3D para blindaje de roca contra radiación GCR/SPE.
     f) Formulación QUBO / QAOA: Hamiltoniano de optimización combinatoria multi-vehículo para ruteo de rescate coordinado bajo ventana de hipoxia.

5. ARQUITECTURA DE ORQUESTACIÓN ROBÓTICA MULTI-ACTOR (JPL CADRE ALIGNED)
   - Especificación de los 4 actores 3D: Astronauta EVA, Dron Hexacóptero Sky-Crane, Rover Presurizado 6x6, Satélite Orbital.
   - Protocolo de Rescate Autónomo en 4 Etapas ante Tormenta Solar e Incapacitación.
   - Física del malacate/tether (cable de kevlar) para remolque de la cápsula de oxígeno desviada.
   - Integración del objetivo científico en Boxwork (Curiosity 2025): perforación LIBS/ChemCam, retorno de muestras y penalización ergonómica en tiempo real.

6. ENJAMBRE MULTI-AGENTE Y PRESUPUESTO DE CÓMPUTO ($1.500 USD ADAPTATION LABS / DEEPSEEK FLASH)
   - Topología y roles de los 6 agentes concurrentes: [ORCHESTRATOR], [TOPO-THEMIS], [FLIGHT-SURGEON], [PLSS-CHOKED-FLOW], [ROVER-DRILL], [DRONE-WINCH], [RAD-SHIELD].
   - Esquemas JSON de entrada y salida estructurada para cada agente.
   - Estrategia de llamadas paralelas streaming, cálculo de consumo de tokens y cómo justificar el uso de LLMs de frontera ante el jurado de Best Use of Technology.
   - Modo dual: Ejecución física local determinista (0ms) conmutada en caliente a inferencia real paralela vía API Key.

7. MOTOR DE VOZ BIDIRECCIONAL, TELEMETRÍA ACÚSTICA Y PLAYGROUND DEL JURADO
   - Pipeline de Web Speech API + Intent Parser determinista en español e inglés.
   - Generador de Quindar Tones (2525 Hz / 2475 Hz) y síntesis de voz con radio-filtro.
   - Matriz de 6 comandos de voz rápidos de 1-clic ("Judge 1-Click Voice Test") con visualizador FFT en vivo.

8. ESPECIFICACIÓN DEL MOTOR 3D / SHADERS GLSL Y SISTEMA VISUAL (AAA SPECTACLE)
   - Pipeline Three.js r128+ / WebGL / Shaders GLSL para las 6 capas multiespectrales (HiRISE, MOLA, THEMIS, CRISM, RAD, Gradiometría Cuántica de Tubos de Lava).
   - Sistema de partículas para la tormenta de polvo Haboob (20.000 partículas con curl noise) y fog volumétrico.
   - HUD aeroespacial translúcido estilo SpaceX Dragon / Palantir Gotham / JPL Ops.
   - Conmutación suave de 5 cámaras cinemáticas con interpolación lerp.

9. ROADMAP DE EJECUCIÓN SPRINT 48 HORAS (VIERNES 13 A DOMINGO 15 NOVIEMBRE)
   - Cronograma por bloques de 6 horas: congelamiento de código 4 horas antes del cierre del domingo.
   - Asignación de tareas, checklists de QA, plan de contingencia offline/CORS.

10. GUIÓN DEL VIDEO DE 30 SEGUNDOS Y ESTRATEGIA DE PRESENTACIÓN (PITCH DE IMPACTO)
    - Guión segundo a segundo (0-7s Problema, 8-20s Acción y Circo 3D, 21-30s Resolución Física y Victoria).
    - Cómo armar el repositorio de GitHub y la página de entrega oficial de NASA Space Apps para obtener la máxima puntuación en los 5 criterios de la rúbrica.

Redacta este documento con el máximo rigor, especificidad matemática y profundidad ingenieril. No omitas fórmulas, parámetros ni esquemas técnicos.
"""

def main():
    print("Iniciando consulta a Gemini 4 Carbon via Vertex AI...")
    client = genai.Client(
        vertexai=True,
        project="project-e0ad10c9-0b2f-4dc0-ac6",
        location="global"
    )

    response = client.models.generate_content(
        model="gemini-4-carbon",
        contents=PROMPT,
        config=types.GenerateContentConfig(
            thinking_config=types.ThinkingConfig(thinking_level="medium"),
            max_output_tokens=65536
        )
    )

    text = response.text
    meta = response.usage_metadata
    prompt_tokens = getattr(meta, 'prompt_token_count', 'None')
    candidate_tokens = getattr(meta, 'candidates_token_count', 'None')
    thinking_tokens = getattr(meta, 'thoughts_token_count', 'None')
    today_str = datetime.now().strftime("%Y-%m-%d")

    yaml_header = f"""---
model: gemini-4-carbon
provider: google-cloud-vertex-ai
prompt_tokens: {prompt_tokens}
candidate_tokens: {candidate_tokens}
thinking_tokens: {thinking_tokens}
date: {today_str}
title: Plan Maestro Tecnico y Arquitectura de Mision AEGIS-MARS Top 1% NASA Space Apps 2026
---

"""
    full_content = yaml_header + text

    # Guardar en carbon/
    os.makedirs("carbon", exist_ok=True)
    carbon_path = os.path.join("carbon", "nasa_space_apps_2026_top1_plan.md")
    with open(carbon_path, "w", encoding="utf-8") as f:
        f.write(full_content)
    print(f"Guardado exitosamente en: {carbon_path}")

    # Guardar en la raiz del proyecto
    root_path = os.path.join(".", "NASA_SPACE_APPS_2026_PLAN.md")
    with open(root_path, "w", encoding="utf-8") as f:
        f.write(full_content)
    print(f"Guardado exitosamente en: {root_path}")
    print(f"Metricas: prompt={prompt_tokens}, candidate={candidate_tokens}, thinking={thinking_tokens}")

if __name__ == "__main__":
    main()
