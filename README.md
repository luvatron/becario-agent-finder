# Becario Finder Agent

Agente y buscador automatizado de vacantes de **Becario / Practicante / Intern / Trainee** adaptable a **cualquier carrera universitaria** (Ingeniería, TI, Datos, Administración, Finanzas, Marketing, Diseño, Derecho, Psicología, etc.).

Combina extracción automatizada de vacantes desde **dos canales complementarios**:
1. **Portales propios de empresas** (consultando directamente las APIs públicas de **Workday, Greenhouse, Lever, Ashby, SmartRecruiters y Amazon Jobs** para detectar vacantes que muchas empresas no publican en bolsas externas).
2. **Bolsas de trabajo** (**LinkedIn, Indeed, Get on Board**, más soporte opcional para **JSearch** y **Adzuna**).

Incluye deduplicación cruzada e histórica para no repetir ofertas ya vistas, evaluación personalizada frente al perfil del estudiante mediante una *Agent Skill* que genera **dos reportes independientes** (bolsas vs. portales corporativos), y plantillas limpias de CV (LaTeX/Overleaf) y cartas de presentación compatibles con filtros ATS.

---

## Características Principales

- **100% configurable por carrera y ciudad:** Todas las búsquedas en bolsas (`config/busquedas.json`) y el catálogo de empresas con filtro geográfico (`config/portales_empresas.json`) se definen en JSON, sin tocar código Python.
- **Búsqueda directa en portales propios de empresas:** Incluye 32 empresas preconfiguradas de múltiples industrias (Consumo Masivo, Marketing, Finanzas, Banca, Manufactura, Automotriz, Operaciones, Consultoría, Diseño y Tecnología) y extrae descripciones completas directamente de sus sistemas ATS.
- **Dos reportes separados por búsqueda:** Evalúa por separado `reportes/YYYY-MM-DD_bolsas.md` y `reportes/YYYY-MM-DD_portales_empresas.md` frente a la rúbrica `1–10` de tu `config/perfil.md`.
- **Deduplicación segura sin pérdida de vacantes:** Deduplica por URL y por `(empresa, título)` entre portales y bolsas, y solo marca las vacantes como vistas (`--mark-seen`) después de que los reportes se guardaron con éxito.
- **Filtros anti-ruido multicarrera:** Conserva internships válidos de cualquier carrera (como *Brand Management Intern*, *Project Manager Intern* o *Product Manager Intern*) mientras descarta puestos senior, reclutadores de campus y falsos positivos geográficos (como *New Mexico* en EE. UU.).
- **Kit completo para postular:** Incluye plantillas de CV de 1 página en **LaTeX (Overleaf)** en español e inglés, plantilla de carta de presentación y guía de canales para estudiantes en México y LATAM.

---

## Estructura del Proyecto

```text
becario-finder-agent/
├── .agents/skills/intern-finder/SKILL.md   # Instrucciones para el agente de IA
├── config/
│   ├── busquedas.example.json              # Plantilla de búsquedas en bolsas por carrera/ciudad
│   ├── portales_empresas.example.json      # Catálogo multicarrera de portales propios de empresas
│   └── perfil.example.md                   # Plantilla de perfil académico y rúbrica 1–10
├── docs/
│   └── canales_busqueda_mx.md              # Guía de portales estudiantiles y rutina semanal
├── scripts/
│   ├── buscar_vacantes.py                  # Script CLI principal (portales + bolsas + deduplicación)
│   ├── portales_empresas.py                # Conectores directos a Greenhouse, Lever, Ashby, Workday, etc.
│   └── filtros.py                          # Filtros compartidos de título, ubicación e IDs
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
Copy-Item config\portales_empresas.example.json config\portales_empresas.json
```

Edita `config/perfil.md` con tu carrera, semestre, horarios disponibles, habilidades e idiomas; ajusta `config/busquedas.json` con los términos de búsqueda de tu área; y opcionalmente personaliza empresas o ciudades permitidas en `config/portales_empresas.json`.

### 3. Ejecuta el buscador
```powershell
python scripts/buscar_vacantes.py --hours-old 168
```

Opciones útiles del CLI:
- `--config ruta/a/busquedas.json`: Configuración de bolsas (por defecto `config/busquedas.json` o `config/busquedas.example.json`).
- `--portals-config ruta/a/portales_empresas.json`: Catálogo de portales corporativos (por defecto `config/portales_empresas.json` o `config/portales_empresas.example.json`).
- `--only-portals`: Busca únicamente en los portales propios de las empresas.
- `--skip-portals`: Busca únicamente en bolsas de trabajo tradicionales.
- `--companies "P&G,Amazon,BBVA,Bosch"`: Filtra empresas específicas del catálogo.
- `--list-portals`: Lista todas las empresas configuradas en el catálogo y termina.
- `--hours-old 168`: Antigüedad máxima en horas para bolsas de trabajo (por defecto `168` = 7 días).
- `--results-per-query 12`: Resultados solicitados por búsqueda en bolsas.
- `--include-seen`: Incluye vacantes que ya habían aparecido antes.
- `--mark-seen`: Marca como vistas en `data/vacantes_vistas.json` las vacantes de la última búsqueda (se ejecuta después de guardar los reportes).

Los resultados crudos se guardan separados en `data/ultimas_vacantes_bolsas.json` y `data/ultimas_vacantes_portales_empresas.json` (más `data/ultimas_vacantes.json` con el resumen combinado).

### 4. Úsalo con un Agente de IA
Si usas un IDE o asistente compatible con *Agent Skills* (como Antigravity), simplemente pídele:
> *"Ejecuta el agente buscador de vacantes y genera mis reportes de hoy."*

El agente leerá `.agents/skills/intern-finder/SKILL.md`, correrá `scripts/buscar_vacantes.py`, calificará cada vacante del 1 al 10 frente a tu `config/perfil.md`, guardará **dos reportes independientes** (`reportes/YYYY-MM-DD_bolsas.md` y `reportes/YYYY-MM-DD_portales_empresas.md`) y marcará las vacantes como vistas con `--mark-seen`.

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
