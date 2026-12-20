# Guía de Canales para Buscar Puestos de Becario en México (Cualquier Carrera)

Además de ejecutar el script automático (`scripts/buscar_vacantes.py`), combinar estos canales aumenta drásticamente la tasa de entrevistas para estudiantes universitarios:

---

## 1. Canales Automáticos (integrados en `scripts/buscar_vacantes.py`)
- **Portales propios de empresas** (`config/portales_empresas.example.json`) — Consulta directa a las APIs de **Workday, Greenhouse, Lever, Ashby, SmartRecruiters y Amazon Jobs** en 32 empresas de Consumo Masivo, Banca, Finanzas, Manufactura, Automotriz, Operaciones, Marketing y Tecnología (muchas vacantes corporativas se publican solo ahí).
- **LinkedIn Jobs** — Multinacionales, consultoras y empresas medianas.
- **Indeed** — Alto volumen en casi todas las carreras y ciudades.
- **Get on Board** *(opcional)* — Startups y empresas digitales en México y LATAM (ideal para TI, Datos, Diseño UX/UI, Producto y Marketing Digital).

---

## 2. Portales con Mayor Volumen de Becarios en México (Revisión Directa)

1. **Bolsa de Trabajo de tu Universidad (Prioridad #1):**
   - Menor competencia que los portales públicos y empresas que respetan horarios de 4–6 horas diarias.
   - Ejemplos: Bolsa de Trabajo UNAM (`bolsadetrabajo.unam.mx`), IPN, UAM, Tec de Monterrey, etc.
2. **Probecarios (`https://www.probecarios.com/`):**
   - Especializado 100% en estudiantes universitarios (becas de 5–6 h/día con seguro y liberación de prácticas/servicio social).
   - Tiene filtros por todas las áreas: *Físico-Matemáticas e Ingenierías*, *Económico-Administrativas*, *Ciencias Sociales y Humanidades*, *Ciencias de la Salud*, etc.
3. **OCCMundial (`https://www.occ.com.mx/`):**
   - Filtra siempre por: **Fecha (últimos 7 días)** + **Jornada (Medio tiempo)** + tu ciudad/estado + palabra clave `becario [tu área]`.
4. **Computrabajo (`https://mx.computrabajo.com/`):**
   - Excelente para empresas medianas, parques industriales y áreas administrativas, operativas, comerciales y de TI.
5. **FirstJob (`https://firstjob.me/`):**
   - Enfocado en programas *Trainee*, semilleros y prácticas corporativas en grandes empresas.

---

## 3. Rutina Semanal Recomendada (20 min al día)
- **Lunes y Jueves:** Correr `python scripts/buscar_vacantes.py --hours-old 168` para revisar vacantes nuevas sin duplicados.
- **Martes y Viernes:** Revisar en 15 minutos **Bolsa Universitaria + Probecarios + OCCMundial / Computrabajo** filtrando por los últimos 7 días.
- **Calidad > Cantidad:** Adapta las 2 líneas del *Perfil Profesional* de tu CV a cada área y envía 5–10 postulaciones bien enfocadas por semana.
