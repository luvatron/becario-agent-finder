---
name: intern-finder
description: >-
  Busca, filtra y califica vacantes de Becario / Practicante / Intern / Trainee
  para estudiantes universitarios de cualquier carrera, comparándolas contra el
  perfil del candidato en config/perfil.md. Usa esta skill cuando el usuario
  pida buscar vacantes de becario, actualizar su reporte de empleos o ejecutar
  el agente buscador de trabajo.
---

# Buscador de Vacantes de Becario / Practicante (Multicarrera)

Esta skill ejecuta el flujo completo para encontrar vacantes recientes de
**Becario / Practicante / Intern / Trainee** alineadas a la carrera, semestre,
ubicación, horarios e idioma de cualquier estudiante, evitar duplicados ya
vistos y calificarlas del **1 al 10**.

## Archivos del Proyecto

- Perfil y criterios de calificación del estudiante: `config/perfil.md` (si no existe, usar `config/perfil.example.md` y pedir al usuario personalizarlo)
- Configuración de búsquedas por carrera/ciudad: `config/busquedas.json` (respaldo: `config/busquedas.example.json`)
- Script de extracción: `scripts/buscar_vacantes.py`
- Resultados crudos de la última ejecución: `data/ultimas_vacantes.json`
- Historial de vacantes ya vistas (deduplicación): `data/vacantes_vistas.json`
- Reportes generados: `reportes/YYYY-MM-DD.md`

## Procedimiento Paso a Paso

1. **Leer el perfil del estudiante**:
   - Lee `config/perfil.md` (si todavía no existe, informa al usuario que copie `config/perfil.example.md` a `config/perfil.md` o ayúdale a crearlo).
   - Ten presentes su carrera, semestre actual, habilidades/herramientas, disponibilidad horaria, zonas de traslado y nivel de idioma.

2. **Ejecutar el script de búsqueda**:
   ```powershell
   python scripts/buscar_vacantes.py --hours-old 168
   ```
   - Si el usuario pide un rango distinto o repetir vacantes ya vistas, ajusta `--hours-old` o agrega `--include-seen`.

3. **Leer y evaluar `data/ultimas_vacantes.json`**:
   - Si `new_vacancies_count` es `0`, informa brevemente que no hubo vacantes nuevas en la ventana elegida (y reporta cualquier advertencia en `warnings`).
   - Si hay vacantes nuevas, evalúa cada una contra `config/perfil.md`:
     - Asigna un **Score (1–10)** siguiendo la rúbrica de `config/perfil.md`.
     - Verifica compatibilidad de **carrera/área**, **semestre requerido**, **horario** (medio tiempo / flexible vs. tiempo completo presencial), **traslado/remoto** y **nivel de idioma**.
     - Descarta puestos que no sean genuinamente de becario/practicante o que correspondan a áreas sin relación con el perfil.

4. **Guardar el reporte diario**:
   Guarda un reporte en Markdown en `reportes/<YYYY-MM-DD>.md` (usando la fecha local actual) con:
   - Resumen ejecutivo (total encontradas, nuevas evaluadas, top recomendadas).
   - **Top Vacantes Recomendadas** ordenadas de mayor a menor calificación:
     - **Score (X/10)**, Título, Empresa, Ubicación / Modalidad, Fuente y Fecha.
     - **Por qué encaja** (coincidencias con el perfil del estudiante).
     - **Alertas / Brechas** (semestre mínimo, horario, idioma, traslado o herramientas faltantes).
     - **Enlace directo** para postularse.
   - Tabla breve con vacantes de menor puntaje o descartadas, y advertencias técnicas si alguna fuente falló.

5. **Presentar el resumen al usuario**:
   Muestra las mejores vacantes directamente en la respuesta y enlaza el reporte guardado en `reportes/<YYYY-MM-DD>.md`.
