# Becario Finder Agent

Agente y buscador automatizado de vacantes de **Becario / Practicante / Intern / Trainee** adaptable a **cualquier carrera universitaria** (Ingeniería, TI, Datos, Administración, Finanzas, Marketing, Diseño, Derecho, Psicología, etc.).

Combina extracción automatizada de vacantes desde múltiples portales (**LinkedIn, Indeed, Get on Board**, más soporte opcional para **JSearch** y **Adzuna**), deduplicación histórica para no repetir ofertas ya vistas, evaluación personalizada frente al perfil del estudiante mediante una *Agent Skill*, y plantillas limpias de CV (LaTeX/Overleaf) y cartas de presentación compatibles con filtros ATS.

---

## Características Principales

- **100% configurable por carrera y ciudad:** Todas las búsquedas, palabras clave, filtros geográficos y exclusiones se definen en un archivo JSON (`config/busquedas.json`), sin tocar código Python.
- **Evaluación inteligente frente a tu perfil:** Incluye una plantilla de perfil y rúbrica de calificación `1–10` (`config/perfil.md`) que pondera carrera, semestre, disponibilidad horaria, idiomas y zona de traslado.
- **Deduplicación automática:** Guarda las vacantes ya evaluadas en `data/vacantes_vistas.json` para mostrarte solo oportunidades nuevas en cada corrida.
- **Filtros anti-ruido:** Usa coincidencia por límite de palabra (`\b`) para evitar falsos positivos (por ejemplo, `"Internal"` vs `"Intern"`) y permite filtrar resultados de otros países que los portales mezclan en búsquedas remotas.
- **Kit completo para postular:** Incluye plantillas de CV de 1 página en **LaTeX (Overleaf)** en español e inglés, plantilla de carta de presentación y guía de canales para estudiantes en México y LATAM.

---

## Estructura del Proyecto

```text
becario-finder-agent/
├── .agents/skills/intern-finder/SKILL.md   # Instrucciones para el agente de IA
├── config/
│   ├── busquedas.example.json              # Plantilla de búsquedas por carrera/ciudad
│   └── perfil.example.md                   # Plantilla de perfil académico y rúbrica 1–10
├── docs/
│   └── canales_busqueda_mx.md              # Guía de portales estudiantiles y rutina semanal
├── scripts/
│   └── buscar_vacantes.py                  # Script CLI generalizado de extracción y deduplicación
├── templates/
│   ├── CV_Estudiante_ES.tex                # Plantilla de CV (1 página, ATS, Español)
│   ├── CV_Student_EN.tex                   # Plantilla de CV (1 página, ATS, Inglés)
│   └── carta_presentacion.md               # Plantilla breve de carta de presentación
├── .env.example                            # Variables opcionales (JSearch / Adzuna)
├── requirements.txt                        # Dependencias de Python
└── LICENSE                                 # Licencia MIT
```

---

## Inicio Rápido (5 minutos)

### 1. Clona el repositorio e instala dependencias
```bash
git clone https://github.com/TU-USUARIO/becario-finder-agent.git
cd becario-finder-agent
python -m venv .venv
```

En **Windows (PowerShell)**:
```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

En **macOS / Linux**:
```bash
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Crea tu configuración personal (ignorada por Git)
Copia los archivos de ejemplo para personalizarlos con tu carrera, ciudad y habilidades (tus archivos personales están protegidos en `.gitignore` para que nunca subas datos privados por accidente):

```powershell
Copy-Item config\perfil.example.md config\perfil.md
Copy-Item config\busquedas.example.json config\busquedas.json
```

Edita `config/perfil.md` con tu carrera, semestre, horarios disponibles, habilidades e idiomas, y ajusta `config/busquedas.json` con los términos de búsqueda de tu área.

### 3. Ejecuta el buscador
```powershell
python scripts/buscar_vacantes.py --hours-old 168
```

Opciones útiles del CLI:
- `--config ruta/a/busquedas.json`: Usa un archivo de configuración específico (por defecto busca `config/busquedas.json` y, si no existe, `config/busquedas.example.json`).
- `--hours-old 168`: Antigüedad máxima en horas (por defecto `168` = 7 días).
- `--results-per-query 12`: Resultados solicitados por búsqueda.
- `--include-seen`: Incluye vacantes que ya habían aparecido antes.
- `--no-mark-seen`: Ejecuta una prueba sin guardar resultados en el historial de vistos.

Los resultados crudos se guardan en `data/ultimas_vacantes.json`.

### 4. Úsalo con un Agente de IA
Si usas un IDE o asistente compatible con *Agent Skills* (como Antigravity), simplemente pídele:
> *"Ejecuta el agente buscador de vacantes y genera mi reporte de hoy."*

El agente leerá `.agents/skills/intern-finder/SKILL.md`, correrá `scripts/buscar_vacantes.py`, calificará cada vacante del 1 al 10 frente a tu `config/perfil.md` y guardará el reporte ordenado en `reportes/YYYY-MM-DD.md`.

---

## Ejemplos de Adaptación a Otras Carreras

En `config/busquedas.json` solo cambias los objetos dentro de `"searches"` (y puedes desactivar `"enable_getonboard": false` si tu carrera no es de tecnología/diseño/producto):

- **Administración / Finanzas / Contabilidad:** `"becario finanzas analisis"`, `"becario administracion excel"`, `"practicante contabilidad auditoria"`.
- **Marketing / Comunicación / Diseño:** `"becario marketing digital"`, `"becario diseño grafico UX"`, `"practicante redes sociales contenido"`.
- **Ingeniería Industrial / Mecánica / Logística:** `"becario ingenieria industrial procesos"`, `"becario cadena de suministro logistica"`, `"practicante calidad manufactura"`.
- **Derecho / Relaciones Internacionales / RH:** `"becario derecho corporativo"`, `"becario recursos humanos reclutamiento"`, `"practicante comercio exterior"`.
- **TI / Software / Datos / Cloud:** `"becario desarrollo software"`, `"becario datos BI excel"`, `"becario QA testing"`, `"becario TI redes soporte"`.

---

## Privacidad y Buenas Prácticas
- Nunca subas tu `config/perfil.md`, tu `.env`, tus CVs personales ni la carpeta `reportes/` a un repositorio público (`.gitignore` ya los excluye por defecto).
- Este proyecto solo automatiza consultas públicas y organiza la información para ayudarte a decidir dónde postularte manualmente; no envía postulaciones automáticas ni evade protecciones anti-bot.

---

## Licencia
Distribuido bajo licencia **MIT**. Consulta [LICENSE](./LICENSE) para más detalles.
