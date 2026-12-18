# Reglas de Negocio · Tablero de Control Estratégico y Táctico (CMI) PMO

## 1. Propósito y Alcance del Tablero
El Tablero CMI PMO es el instrumento ejecutivo y táctico para la supervisión integral de proyectos estratégicos de Linktic. Consolida en una vista unificada tres dimensiones de control:
1. **Dimensión Operativa / Táctica:** Nivel de avance en el ciclo de vida de desarrollo de software y construcción de entregables.
2. **Dimensión Estratégica / Contractual:** Porcentaje de cumplimiento formal frente a los compromisos entregados y aceptados formalmente por el cliente.
3. **Dimensión Financiera y de Costos (EVM):** Valor contractual, facturación con/sin IVA, recaudo, control de costos, índices de desempeño ($CPI_P$, $CPI_F$, $ICFF$), nómina y márgenes de rentabilidad.

---

## 2. Gobernanza de Indicadores Operativos CMI

### 2.1. Escala Oficial CMI por Entregable PMO
Cada unidad de medición contractual es evaluada bajo los 5 cubos de la escala oficial de entregables:
* **`100,00%` (1.00):** **Entregado / En Producción.** Ítems formalmente recibidos, desplegados en producción o con avance ponderado $\ge 99,9\%$.
* **`75,00%` (0.75):** **En Pruebas UAT del Cliente.** Funcionalidades en proceso de validación o aceptación formal.
* **`50,00%` (0.50):** **En Curso > 80%.** Funcionalidades en desarrollo/QA avanzado con avance superior al 80%.
* **`20,00%` (0.20):** **En Curso 50% – 80%.** Funcionalidades en construcción con avance en rango medio.
* **`0,00%` (0.00):** **En Curso < 50% / Inicial.** Funcionalidades en levantamiento, diseño o avance inferior al 50%.

### 2.2. Indicador Táctico (% de Avance Ponderado)
* **Definición:** Refleja el avance real en la tubería de construcción según el estado de madurez de cada entregable.
* **Fórmula:**
  $$\text{Indicador Táctico} = \frac{\sum_{i=1}^{n} \text{Valor en Escala CMI}(E_i)}{n}$$
  *(Donde $E_i$ es el entregable $i$ y $n$ es el total de entregables medibles).*

### 2.3. Indicador Estratégico (% de Cumplimiento Contractual)
* **Definición:** Proporción de entregables completados formalmente al 100% sobre el alcance contractual total comprometido.
* **Fórmula:**
  $$\text{Indicador Estratégico} = \frac{\text{Entregables al 100\% (en producción / formalmente entregados)}}{\text{Total de entregables comprometidos}} = \frac{d}{n}$$

### 2.4. Unidad Oficial de Gobierno
* **Regla General:** Para proyectos en Azure DevOps, la unidad contractual de gobierno CMI se mide sobre las **Épicas (Epics / Frentes)**.
* **Desglose de Soporte:** En callouts y fichas de detalle se presenta la trazabilidad técnica viva de **Funcionalidades (Features)** e **Historias de Usuario (HU)**, sin alterar la unidad oficial de gobierno.

---

## 3. Reglas Específicas y Excepciones por Proyecto

> **Regla vigente (18-dic-2026): sin excepciones por proyecto.**
> Desde el 18-dic-2026, por decisión del usuario, el CMI mide **todas las épicas y funcionalidades vigentes de Azure DevOps**. Solo se excluye lo que está en estado Removido. Quedan sin efecto los recortes por proyecto:
> - **348:** ya no solo las 2 épicas de certificación.
> - **421:** ya no solo los 2 frentes de producto; entran Transversales, QA, Control de Sprints y Requerimientos Contractuales.
> - **419:** entra el Seguimiento Transversal Linktic.
> - **453:** entran los CU transversales del Foco A.
> - **Cerradas o entregadas sin HU:** cuentan con 0% en todos los proyectos.
>
> Además, el tablero queda tal como está en Azure: sale toda funcionalidad o épica que no exista como vigente en el proyecto de Azure (`quitar_ausentes_azure`; p. ej. 348 · 194933 «Limpieza Datos» y su épica 194925). Al corte del 18-dic los 18 proyectos cuadran 1 a 1 con Azure en épicas y funcionalidades (348 = 148).
> Las filas siguientes quedan como histórico.

| Proyecto | Unidad de Gobierno CMI | Indicador Táctico | Indicador Estratégico | Regla de Negocio Específica |
| :--- | :---: | :---: | :---: | :--- |
| **005** · Positiva SGDEA 2026 - 3T | **63 Funcionalidades** | `74,72%` | `69,84%` (44/63) | **Captura Azure DevOps viva:** 63 funcionalidades, 250 HUs (153 terminadas en producción). Incorporación formal de deuda técnica y evolutivos cerrados. Preservación estricta de libros financieros. |
| **POS** · Core Positiva (Consolidado) | **57 Funcionalidades** (50 del 355 + 7 del 416) | `34,94%` | `0,00%` (0/57) | Desde el 09-dic-2026 se mide por funcionalidades con HU (regla general, en vivo desde Azure). El 416 deja de medirse como 2 ramos fijos (29%). Comparte libro financiero consolidado (carpeta 416). |
| **384** · Core Fiduprevisora | **33 Épicas** | `42,42%` | `3,03%` (1/33) | Evaluado sobre las 33 épicas válidas de Azure DevOps con soporte técnico de >500 funcionalidades (90 en producción). |
| **419** · Depósitos Judiciales | **234 Funcionalidades (DEP + RAMA, en vivo)** | `65,46%` | `36,75%` (86/234) | **En vivo desde Azure (decisión PMO 09-dic-2026):** regla general por funcionalidades sobre DEP + RAMA. Antes: táctico fijo 11,96% y estratégico sobre 466 contractuales. El indicador de éxito (cronograma dual B.3) se mantiene. |
| **420** · Pólizas de Salud | **12 Frentes** | `0,00%` | `0,00%` (0/12) | Incorporación formal de dimensión financiera completa (EVM, Costos, Nómina y Márgenes) según libro contable oficial `420 Indicadores FInancieros 20261110.xlsx`. |
| **421** · BALÚ | **91 Funcionalidades de Producto** (desde 01-dic-2026) | `68,80%` | `21,98%` (20/91) | **Blindaje de Producto:** Evaluado exclusivamente sobre sus 2 Frentes de cara al cliente: *Afiliaciones y Novedades* (62 func.) y *Sistema de Recaudo y Cartera* (29 func.). El universo crece con lo que Azure asigne a esos 2 frentes (56 → 91 aceptado por el usuario el 01-dic). **Exclusión permanente:** 10 func. de `Funcionalidades Transversales` y 2 func. de `Automatización QA`. RQC Balú 44,29% (279/630). |
| **453** · Monitoreo CPE 2026 | **71 Casos de Uso** (45 medibles) | `47,85%` | `39,44%` (28/71) | **Medición Exclusiva por Casos de Uso:** Evalúa el campo Estado Interno `estados_453`. Excluye CUs en `10. Transversal`. Incorpora Focos (A, B, C, D) con fechas de Línea Base vs Reprogramada e hitos de release por iteración. |
| **456** · Innovación Aeronáutica | **19 Funcionalidades (en vivo)** | `15,79%` | `0,00%` (0/19) | **En vivo desde Azure (decisión PMO 09-dic-2026):** regla general por funcionalidades. Antes: 24,00% / 1 de 6 entregables fijos. Los 6 hitos contractuales siguen en el indicador de éxito. |
| **348** · SGDEA Acueducto | **20 Funcionalidades** | `90,85%` | `85,00%` (17/20) | **Filtro Oficial PMO:** Restringido a las 2 Épicas de Certificación (*Certificación Temáticos* con 4 func. y *Certificación CORE* con 16 func.) con 397 HUs activas. Libro financiero oficial propio `Indicadores 348 20261110.xlsx`. |
| **397** · Core Andina | **205 Funcionalidades (en vivo)** | `84,83%` | `78,54%` (161/205) | **En vivo desde Azure (decisión PMO 09-dic-2026):** regla general por funcionalidades. Antes: 97,06% / 91,18% fijos del Excel (34 frentes, rotulados como 57 épicas). |
| **457** · Portales La Equidad | **5 Épicas** | `64,00%` | `40,00%` (2/5) | Ingesta por Captura Directa desde Azure DevOps (`opOnly: true`). 2 épicas al 100% (*Portal Formación* y *Portal Clientes*). |
| **020** · Servicios de Analítica | **2 Épicas** | `50,00%` | `0,00%` (0/2) | Ingesta por Captura Directa desde Azure DevOps (`opOnly: true`). 2 épicas activas (*OPERACIÓN* al 86,98% y *SOPORTE* al 94,44% en Escala CMI 50%). |
| **461** · OpenRendix-e (CNE, antes Cuentas Claras) | **32 Funcionalidades** | `33,22%` | `6,25%` (2/32) | Ingesta por Captura Directa desde Azure DevOps (`opOnly: true`). **Proyecto interno sin puesta en producción:** se aplica la hoja 461 de *Homologación estados Azure proyectos V2.xlsx*; el estado terminal (100%) es `7.2 Aprobación por cliente a QA` y los estados 8.x–10 no se usan (`HOMOLOGACION_ESTADOS` en `enrich_func_cmi.py`). **Táctico con pesos propios (decisión PMO 04-dic):** `7.1 Pruebas QA` = 75%, `6.4 Desplegado QA` = 50% y desde `6. En Desarrollo` (6, 6.1, 6.2, 6.3) = 20% en la Escala CMI; el resto sigue la regla general (`ESCALA_CMI_PROYECTO` en `enrich_func_cmi.py` y `huEscalaPmo` del HTML). |

### 3.1. Marco de Gestión de Defectos (Bugs), Curva ANS y Liquidación Comercial en Proyecto 419 (Depósitos Judiciales)
En el marco de la supervisión integral de Depósitos Judiciales, el proyecto incorpora un módulo especializado para la gobernanza de defectos técnicos (Bugs) con las siguientes reglas de negocio:

1. **Segmentación de Variantes Operativas (Bug´s de Desarrollo - Fuente de información Azure DevOps Linktic):**
   * La medición de defectos se divide en dos frentes operacionales con dinámicas de desarrollo independientes:
     * **Depósitos Judiciales (BAC - Banco Agrario de Colombia):** 1.265 bugs (68,9% del volumen global).
     * **Rama Judicial:** 571 bugs (31,1% del volumen global).
   * **Universo Total Auditado:** 1.836 work items de tipo Bug consolidados con doble validación al 100% en Azure DevOps.

2. **Compromiso Contractual y Tiempos de Respuesta (ANS):**
   * **Meta ANS Contractual:** Tiempo máximo de resolución esperado $\le 3,0$ días hábiles.
   * **Tiempo Promedio Global:** 15,2 días de resolución (con una mediana de 6,7 días).
   * **Fórmula de Brecha ANS por Sprint:**
     $$\text{Brecha ANS} = T_{\text{cons}} - 3,0\text{ días}$$
     *(Donde $T_{\text{cons}}$ es el tiempo promedio ponderado de resolución del sprint).*
   * **Criterio Semafórico ANS:**
     * **Verde (`good`):** *Cerca al ANS* ($\le 6,0\text{ d}$, brecha $\le +3,0\text{ d}$).
     * **Amarillo (`warn`):** *Fuera de ANS Moderado* ($> 6,0\text{ d}$ y $\le 8,0\text{ d}$, brecha entre $+3,1\text{ d}$ y $+5,0\text{ d}$).
     * **Rojo (`crit`):** *Fuera de ANS Crítico* ($> 8,0\text{ d}$, brecha $> +5,0\text{ d}$).

3. **Curva de Eficiencia Operativa (S1 ➔ S7):**
   * El indicador evalúa la evolución de los tiempos entre el arranque del proyecto y el sprint vigente:
     $$\text{Reducción de Tiempo} = \frac{T_{\text{S1}} - T_{\text{S7}}}{T_{\text{S1}}} \times 100 = \frac{25,0\text{ d} - 5,4\text{ d}}{25,0\text{ d}} \times 100 = 78,4\%$$
   * Esta reducción del **78,4%** en tiempos de atención certifica la curva de aprendizaje, estabilización de código y madurez en la mesa de soporte.

4. **Reglas de Conciliación de Bug´s con Reportados por Cliente (Rango B59:F63):**
   * Los defectos reportados se someten a mesas de conciliación técnica periódicas con el cliente (Banco Agrario / Rama Judicial) para definir los defectos imputables y su liquidación económica:
     * **Sprint 01:** 406 bugs Linktic $\rightarrow$ **$35.000.000 COP** (Conciliado y Facturado).
     * **Sprint 02:** 175 bugs Linktic $\rightarrow$ **$21.000.000 COP** (Conciliado y Facturado).
     * **Sprint 03:** 309 bugs Linktic vs 188 cliente (69 bugs formalmente acordados) $\rightarrow$ **$74.000.000 COP** (Conciliado y Facturado).
     * **Subtotal Facturado/Liquidado:** **$130.000.000 COP**.
     * **Sprint 04:** 231 bugs Linktic vs 250 cliente $\rightarrow$ En proceso de concertación (*Mesa Técnica en Curso*).

5. **Auditoría de Testigos en Azure DevOps:**
   * Toda cifra y estado conciliado cuenta con respaldo en work items específicos tipo Bug registrados en Azure DevOps (con ID, título, fecha de creación `fc`, fecha de resolución `fr`, severidad y tiempo efectivo transcurrido), garantizando trazabilidad y transparencia contractual.

---

## 4. Reglas Operativas y Tratamiento de Work Items (Azure DevOps)

1. **Depuración de HU Activas:**
   * Solo suman al cálculo las Historias de Usuario activas. Se descartan ítems en estados `EXCLUIR`, `OMITIR`, `X. Removido` o en papelera.
   * Las HU removidas no aportan al numerador ni al denominador del avance.
2. **Cálculo de Avance de Funcionalidades:**
   * El % de avance de una funcionalidad es el promedio aritmético ponderado de sus HUs activas hijas. Si no cuenta con HUs con avance, se registra como `null`.
3. **Consistencia Jerárquica del Árbol:**
   * Toda HU debe pertenecer a una funcionalidad existente, y toda funcionalidad a una Épica visible. Los ítems sin asignación se agrupan bajo `(sin frente)` para visibilidad del 100% de la carga.

---

## 5. Reglas Financieras y Gestión del Valor Ganado (EVM)

### 5.1. Tratamiento del IVA y Cifras Contractuales
* **Conmutador Global `Sin IVA` / `Con IVA`:** Permite evaluar el contrato, plan de facturación y facturación real en valor neto o con el 19% de IVA aplicado.

### 5.2. Bloque de Costos (`costBlock`)
* **Dimensiones Comparativas:** Presupuesto (`PPTO`), Proyección (`FCST`) y Costo Ejecutado (`REAL`).
* **Variaciones:** `FCST vs PPTO`, `REAL vs PPTO` y `REAL vs FCST`.
* **Indicador de Ejecución Presupuestal:**  
  * **`Ejecución REAL/PPTO`:** Relación porcentual entre el costo real acumulado y el presupuesto asignado ($\text{REAL} / \text{PPTO}$).
  * **`Cumpl. REAL / FCST`:** Relación porcentual entre el costo real y el forecast proyectado ($\text{REAL} / \text{FCST}$).

### 5.3. Índices de Desempeño EVM (`evmCard`)
* Se presentan dos escenarios independientes de evaluación de eficiencia: **Escenario PPTO** y **Escenario FCST**.
* **Fórmula del CPI (Cost Performance Index):**
  $$\text{CPI} = \frac{\text{EV · Costo total ejecutado}}{\text{AC · Costo real acumulado}}$$
  *(Donde el numerador representa el valor ganado medido por el costo ejecutado correspondiente al avance físico, y el denominador el costo real devengado).*
* **ICFF (Índice de Cumplimiento Financiero):**
  $$\text{ICFF} = \frac{\text{Valor Facturado}}{\text{Costo Real Incurrido}}$$
* **Semáforos de Rendimiento Financiero:**
  * **Verde:** $\text{CPI} \ge 1.0$ (eficiencia en costos / bajo presupuesto).
  * **Amarillo:** $0.85 \le \text{CPI} < 1.0$ (desviación controlada).
  * **Rojo:** $\text{CPI} < 0.85$ (sobrecosto crítico).

---

## 6. Reglas de Trazabilidad y Fechas de Actualización

1. **Doble Fecha de Corte Independiente:**
   * **Fecha Operativa:** Fecha del último corte de snapshots / sincronización de Azure DevOps por proyecto (ej. `29-Oct-2026`).
   * **Fecha Financiera:** Fecha oficial de los libros Excel financieros locales (ej. `01-Oct-2026` o `07-Oct-2026`).
2. **Proyectos Solo Operativos (`opOnly: true`):**
   * Aquellos proyectos sin libro financiero cargado en `Información Financiera` (ej. 457, 020) muestran la nota aclaratoria `finNote` y no alteran los totales consolidados de facturación, costos ni caja del portafolio.

---

## 7. Reglas de Presentación Ejecutiva y Visualización UX/UI v2

### 7.1. Trilogía de Indicadores CMI en Ficha de Proyecto (.cmi-hero)
La vista superior de detalle de cada proyecto presenta el desempeño jerárquico bajo tres dimensiones estandarizadas:
1. **01 · Indicador Estratégico:**
   * Mide el porcentaje de cumplimiento formal de entregables completados al 100% y aceptados por el cliente (d/n).
   * Presenta la relación cuantitativa (d de n al 100%) y la píldora semafórica de favorabilidad.
2. **02 · Indicador de Éxito:**
   * Reservado para la medición del beneficio, adopción o resultado de negocio particular de cada proyecto.
   * Se inicializa en estado Por definir con estado Pendiente, preparatorio para la captura de métricas individuales de éxito por proyecto.
3. **03 · Indicador Táctico:**
   * Mide el avance promedio en la tubería de construcción evaluado bajo la escala CMI PMO (0%, 20%, 50%, 75% y 100%).
   * Presenta el conteo del universo medible (n en universo) y la píldora semafórica de avance.

### 7.2. Restricciones Negativas de Presentación y Sobriedad Ejecutiva
* **Exclusión Estricta de Campos de Interpretación:** No se despliegan bloques explicativos de interpretación (.cmi-scale-note) al pie de las tarjetas, asegurando un diseño ágil, directo y libre de redundancia teórica.
* **Exclusión de Textos Aclaratorios en Tarjetas:** No se incluyen bloques de texto discursivo (.cmi-description) al interior de las tarjetas hero, garantizando una lectura ejecutiva y cuantitativa sin justificaciones metodológicas.
* **Selector Avanzado de Proyectos (.project-picker-redesign):** La navegación en la sección de detalle dispone de un menú desplegable ordenado numéricamente de menor a mayor (005 ➔ 020 ➔ 348 ➔ 384 ➔ 397 ➔ 416 ➔ 419 ➔ 421 ➔ 453 ➔ 456 ➔ 457 ➔ 461), agrupando a `↳ 355 · Positiva Core` y `↳ 416 · Evolutivos` directamente bajo el proyecto padre 416 (Positiva Core) sin notación redundante "Subproyecto", con buscador reactivo en vivo y conmutador segmentado de subproyectos.