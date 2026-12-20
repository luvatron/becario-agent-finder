---
name: intern-finder
description: >-
  Busca, filtra y califica vacantes de Becario / Practicante / Intern / Trainee
  para estudiantes universitarios de cualquier carrera (tanto en bolsas de
  empleo como directamente en portales propios de empresas), comparándolas
  contra el perfil del candidato en config/perfil.md y generando dos reportes
  independientes. Usa esta skill cuando el usuario pida buscar vacantes de
  becario, actualizar sus reportes de empleos o ejecutar el agente buscador.
---

# Buscador de Vacantes de Becario / Practicante (Multicarrera)

Esta skill ejecuta el flujo completo para encontrar vacantes recientes de
**Becario / Practicante / Intern / Trainee** alineadas a la carrera, semestre,
ubicación, horarios e idioma de cualquier estudiante, evitar duplicados entre
fuentes e históricos, y calificarlas del **1 al 10** en **dos reportes separados**:
uno para **bolsas de trabajo** y otro para **portales propios de empresas**.

## Archivos del Proyecto

- Perfil y criterios de calificación del estudiante: `config/perfil.md` (si no existe, usar `config/perfil.example.md` y pedir al usuario personalizarlo)
- Configuración de búsquedas en bolsas por carrera/ciudad: `config/busquedas.json` (respaldo: `config/busquedas.example.json`)
- Catálogo de portales propios de empresas (multicarrera): `config/portales_empresas.json` (respaldo: `config/portales_empresas.example.json`)
- Script principal de extracción: `scripts/buscar_vacantes.py`
- Módulo de portales corporativos (ATS): `scripts/portales_empresas.py`
- Filtros compartidos (títulos, ubicaciones, deduplicación): `scripts/filtros.py`
- Resultados crudos separados por origen:
  - Bolsas de trabajo: `data/ultimas_vacantes_bolsas.json`
  - Portales propios de empresas: `data/ultimas_vacantes_portales_empresas.json`
  - Resumen combinado: `data/ultimas_vacantes.json`
- Historial de vacantes ya vistas (deduplicación): `data/vacantes_vistas.json`
- Reportes generados (dos archivos separados por búsqueda):
  - `reportes/YYYY-MM-DD_bolsas.md`
  - `reportes/YYYY-MM-DD_portales_empresas.md`

## Procedimiento Paso a Paso

1. **Leer el perfil del estudiante**:
   - Lee `config/perfil.md` (si todavía no existe, informa al usuario que copie `config/perfil.example.md` a `config/perfil.md` o ayúdale a crearlo).
   - Ten presentes su carrera, semestre actual, habilidades/herramientas, disponibilidad horaria, zonas de traslado y nivel de idioma.

2. **Ejecutar el script de búsqueda**:
   - Búsqueda completa (portales propios de empresas + LinkedIn + Indeed + Get on Board):
     ```powershell
     python scripts/buscar_vacantes.py --hours-old 168
     ```
   - Si existe `.venv` en el proyecto, prefiere usar el ejecutable del entorno virtual (`.\.venv\Scripts\python.exe` en Windows o `.venv/bin/python` en macOS/Linux).
   - Opciones útiles:
     - Solo portales propios de empresas: `python scripts/buscar_vacantes.py --only-portals`
     - Solo bolsas de trabajo: `python scripts/buscar_vacantes.py --skip-portals --hours-old 168`
     - Filtrar empresas específicas: `python scripts/buscar_vacantes.py --only-portals --companies "P&G,Amazon,BBVA,Bosch"`
     - Listar empresas configuradas: `python scripts/buscar_vacantes.py --list-portals`
     - Repetir vacantes ya vistas: agrega `--include-seen`.
   - **Importante:** la búsqueda **no** marca las vacantes como vistas todavía; eso se hace en el paso 5, únicamente después de guardar los reportes.

3. **Leer y evaluar los dos archivos de resultados por separado**:
   - **Bolsas de trabajo:** `data/ultimas_vacantes_bolsas.json`
   - **Portales propios de empresas:** `data/ultimas_vacantes_portales_empresas.json`
   - Para cada bloque:
     - Si `new_vacancies_count` es `0`, indícalo en su reporte correspondiente e incluye cualquier advertencia registrada en `warnings`.
     - Si `warnings` reporta bloqueos (`429`, `blocked`), aclara explícitamente en el reporte que una fuente estuvo bloqueada temporalmente (un `0` con bloqueo **no** significa ausencia de vacantes).
     - Si una vacante trae etiqueta `*-POR-CONFIRMAR`, revisa la descripción o el enlace para verificar la ciudad; si queda fuera del alcance del estudiante y no es remota, descártala.
     - Evalúa cada vacante nueva contra `config/perfil.md`:
       - Asigna un **Score (1–10)** siguiendo la rúbrica de `config/perfil.md`.
       - Verifica compatibilidad de **carrera/área**, **semestre requerido**, **horario** (medio tiempo / flexible vs. tiempo completo presencial), **traslado/remoto** y **nivel de idioma**.
       - Descarta puestos que no sean genuinamente de becario/practicante o que correspondan a carreras sin relación con el perfil del estudiante.

4. **Guardar DOS reportes separados por cada búsqueda**:
   Usando la fecha local actual (`YYYY-MM-DD`), guarda dos archivos Markdown independientes (salvo que el usuario haya pedido solo uno con `--only-portals` o `--skip-portals`):
   - **Reporte de Bolsas de Trabajo:** `reportes/<YYYY-MM-DD>_bolsas.md`
   - **Reporte de Portales Propios de Empresas:** `reportes/<YYYY-MM-DD>_portales_empresas.md`

   Cada reporte debe contener:
   - Resumen ejecutivo (fuentes/portales consultados, total extraídas, nuevas evaluadas, top recomendadas).
   - **Top Vacantes Recomendadas** ordenadas de mayor a menor calificación:
     - **Score (X/10)**, Título, Empresa, Ubicación / Modalidad, Fuente y Fecha.
     - **Por qué encaja** (coincidencias con la carrera y habilidades del estudiante).
     - **Alertas / Brechas** (semestre mínimo, horario, idioma, traslado o herramientas faltantes).
     - **Enlace directo** para postularse.
   - Tabla breve con vacantes de menor puntaje o descartadas por área, y advertencias técnicas si alguna fuente o portal falló.

5. **Marcar las vacantes como vistas (solo después de guardar los reportes)**:
   Una vez guardados los reportes en `reportes/`, ejecuta:
   ```powershell
   python scripts/buscar_vacantes.py --mark-seen
   ```
   Si algún reporte no pudo guardarse, **no** ejecutes `--mark-seen` para que esas vacantes no se pierdan en la siguiente corrida.

6. **Presentar el resumen al usuario**:
   Muestra un resumen separado con las mejores vacantes de **Bolsas de Trabajo** y de **Portales Propios de Empresas**, y enlaza ambos archivos guardados (`reportes/<YYYY-MM-DD>_bolsas.md` y `reportes/<YYYY-MM-DD>_portales_empresas.md`).
