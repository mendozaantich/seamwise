# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Authoring source of the SOP pack (single source for the document's Annex A and the software).

Run `python tools/build_sop_pack.py` to regenerate src/seamwise/sops/sop-pack-1.2.json.
Never edit the JSON by hand: the test suite checks that the JSON equals this source.
"""

from __future__ import annotations

import json
import re
from pathlib import Path


def L(en: str, es: str) -> dict[str, str]:
    return {"en": en, "es": es}


def LL(pairs: list[tuple[str, str]]) -> dict[str, list[str]]:
    return {"en": [p[0] for p in pairs], "es": [p[1] for p in pairs]}


def step(n, en, es, *, action=None, checkpoint=None, decision=None, due_hours=None, checkpoint_if=None):
    s = {"n": n, "text": L(en, es)}
    if action:
        s["action"] = action
    if checkpoint:
        s["checkpoint"] = checkpoint
    if checkpoint_if:
        s["checkpoint_if"] = checkpoint_if
    if decision:
        s["decision"] = L(*decision)
    if due_hours is not None:
        s["due_hours"] = due_hours
    return s


ROLES = {
    "analyst": L("Analyst", "Analista"),
    "unit_owner": L("Unit owner", "Responsable de la unidad"),
    "sponsor": L("Sponsor", "Patrocinador"),
    "data_steward": L("Data steward", "Custodio de datos"),
    "reviewer": L("Independent reviewer", "Revisor independiente"),
    "governance_officer": L("Governance and security officer", "Responsable de gobernanza y seguridad"),
}

SOPS = [
    {
        "id": "SOP-01",
        "phase": "1",
        "sections": ["2.1", "2.2", "2.3", "2.4", "12.7"],
        "version": "1.2",
        "title": L("Catalyst register and continuous monitoring", "Registro de catalizadores y monitoreo continuo"),
        "raci": {"R": ["analyst"], "A": ["unit_owner"], "C": ["data_steward"], "I": ["sponsor"]},
        "purpose": L(
            "Keep a register of indicators with documented baselines and watch them at the cadence of their "
            "ecosystem layer, so that the framework advances to analysis only when the trigger rule fires.",
            "Mantener un registro de indicadores con líneas base documentadas y vigilarlos a la cadencia de su capa "
            "del ecosistema, de modo que el marco avance al análisis solo cuando se cumpla la regla de activación.",
        ),
        "scope": L(
            "Every organizational unit that applies the framework; routine operation (Phase 1).",
            "Toda unidad organizacional que aplique el marco; operación rutinaria (Fase 1).",
        ),
        "trigger": L(
            "Adoption of the framework, a newly proposed catalyst, or the quarterly register review.",
            "Adopción del marco, propuesta de un nuevo catalizador o revisión trimestral del registro.",
        ),
        "inputs": LL(
            [
                ("Candidate indicators and their source systems", "Indicadores candidatos y sus sistemas de origen"),
                (
                    "Routine history to compute each baseline (median and spread)",
                    "Historial rutinario para calcular cada línea base (mediana y dispersión)",
                ),
                ("Ecosystem layer and cadence (Table 2.1)", "Capa del ecosistema y cadencia (Tabla 2.1)"),
                ("Event list maintained by the sponsor", "Lista de eventos mantenida por el patrocinador"),
            ]
        ),
        "steps": [
            step(
                1,
                "Register each catalyst: indicator, source system, owner, baseline (median and spread of routine "
                "values), cadence and layer, and its data contract: feed mode, channel, declared fields and owner "
                "(Section 12.7). Register only indicators the unit can act on.",
                "Registrar cada catalizador: indicador, sistema de origen, responsable, línea base (mediana y "
                "dispersión de valores rutinarios), cadencia y capa, y su contrato de datos: modo de alimentación, "
                "canal, campos declarados y responsable (12.7). Registrar solo indicadores sobre los que la unidad "
                "pueda actuar.",
                action="register_catalyst",
            ),
            step(
                2,
                "Reject any indicator without a documented baseline: it cannot trigger.",
                "Rechazar todo indicador sin línea base documentada: no puede activar el marco.",
            ),
            step(
                3,
                "If the unit uses agreed reference lines (Section 2.4), register them for each catalyst: kind, value or "
                "statistic, roles to notify, action on a crossing and effective period. A line never changes a band "
                "or opens Phase 2.",
                "Si la unidad usa líneas de referencia acordadas (2.4), registrarlas para cada catalizador: tipo, valor "
                "o estadística, roles a avisar, acción ante un cruce y vigencia. Una línea nunca cambia una banda ni "
                "abre la Fase 2.",
                checkpoint="sponsor",
            ),
            step(
                4,
                "At each cadence, load the new observation through its contract (form, locker, connector or "
                "allow-listed series); a row that fails a check goes to quarantine with its reason. Band the accepted "
                "observation with the archetype or calibrated table.",
                "En cada cadencia, cargar la nueva observación por su contrato (formulario, casillero, conector o serie "
                "de la lista permitida); la fila que no supera una comprobación pasa a cuarentena con su motivo. "
                "Asignar banda a la observación aceptada con la tabla del arquetipo o la calibrada.",
                action="monitor",
            ),
            step(
                5,
                "Apply trigger rules (a) to (d) to the latest observations; notify the roles of any reference line "
                "crossed.",
                "Aplicar las reglas de activación (a) a (d) a las observaciones más recientes; avisar a los roles de "
                "toda línea de referencia cruzada.",
                decision=(
                    "If any rule fires, open SOP-02 within one business day; otherwise remain in monitoring.",
                    "Si se cumple alguna regla, abrir el SOP-02 en un día hábil; si no, continuar el monitoreo.",
                ),
                due_hours=24,
            ),
            step(
                6,
                "Review the register every quarter: remove inactive catalysts, recheck baselines and reference lines, "
                "and check coverage, the quarantine rate and the feed modes (autonomy ladder, Section 12.7). Also review "
                "the allow-list of external sources.",
                "Revisar el registro cada trimestre: retirar catalizadores inactivos, verificar las líneas base y las "
                "líneas de referencia, y revisar la cobertura, la tasa de cuarentena y el modo de cada fuente "
                "(escalera de autonomía, 12.7). Revisar también la lista permitida de fuentes externas.",
                checkpoint="unit_owner",
            ),
            step(
                7,
                "Change the feed mode of a source only with evidence: after the reconciled cycles, the sponsor approves "
                "one step up, and the governance and security officer also approves the automatic mode, never above "
                "the highest mode set by the three validating instances (Section 12.8). A discrepancy in the "
                "reconciliation moves the source one step down at once.",
                "Cambiar el modo de alimentación de una fuente solo con evidencia: tras los ciclos conciliados, el "
                "patrocinador aprueba subir un escalón, y el responsable de gobernanza y seguridad aprueba además el "
                "modo automático, nunca por encima del modo máximo que fijan las tres instancias validadoras (12.8). "
                "Una discrepancia en la conciliación baja la fuente un escalón de inmediato.",
                checkpoint="sponsor",
            ),
        ],
        "outputs": LL(
            [
                ("Version-controlled catalyst register", "Registro de catalizadores con control de versiones"),
                ("Observation log with bands", "Bitácora de observaciones con bandas"),
                ("Trigger record (rule, date, observation)", "Registro de activación (regla, fecha, observación)"),
                ("Reference-line register with versions", "Registro de líneas de referencia con versiones"),
                ("Data contracts and quarantine log", "Contratos de datos y bitácora de cuarentena"),
            ]
        ),
        "time_limits": L(
            "Observations within the layer cadence; SOP-02 opened within one business day of a trigger.",
            "Observaciones dentro de la cadencia de la capa; SOP-02 abierto un día hábil después de una activación.",
        ),
        "controls": LL(
            [
                ("Detection lead time (Table 8.1)", "Tiempo de anticipación de la detección (Tabla 8.1)"),
                (
                    "Catalysts with a documented baseline: target 100 %",
                    "Catalizadores con línea base documentada: meta 100 %",
                ),
                (
                    "Triggers closed as non-events (alert fatigue)",
                    "Activaciones cerradas sin evento (fatiga de alertas)",
                ),
                ("Crossing-to-action time (Table 8.1)", "Tiempo del cruce a la acción (Tabla 8.1)"),
            ]
        ),
        "running_case": L(
            "Median work-order closing time; baseline 0.5 days; it reads 2 days two weeks running, so rule (b) fires.",
            "Mediana del tiempo de cierre de órdenes de trabajo; línea base 0,5 días; registra 2 días dos "
            "semanas seguidas, por lo que se cumple la regla (b).",
        ),
    },
    {
        "id": "SOP-02",
        "phase": "2",
        "sections": ["2.5"],
        "title": L(
            "Epicenter recognition and provisional sizing",
            "Reconocimiento del epicentro y dimensionamiento provisional",
        ),
        "raci": {"R": ["analyst"], "A": ["unit_owner"], "C": [], "I": ["sponsor", "data_steward"]},
        "purpose": L(
            "Formally recognize and locate each epicenter, name its owner, and record a root-cause hypothesis "
            "and a provisional sizing, using ranges where values are still unknown.",
            "Reconocer y localizar formalmente cada epicentro, designar su responsable y registrar una "
            "hipótesis de causa raíz y un dimensionamiento provisional, con rangos donde aún falten valores.",
        ),
        "scope": L("Every fired trigger or declared event.", "Toda activación o evento declarado."),
        "trigger": L(
            "A trigger record from SOP-01 or a declared event.",
            "Un registro de activación del SOP-01 o un evento declarado.",
        ),
        "inputs": LL(
            [
                ("Trigger record", "Registro de activación"),
                ("Raw values available so far", "Valores brutos disponibles hasta el momento"),
                ("Organizational unit and its archetype", "Unidad organizacional y su arquetipo"),
            ]
        ),
        "steps": [
            step(
                1,
                "Confirm the trigger and locate one or several epicenters; open one record per epicenter with a "
                "unique identifier.",
                "Confirmar la activación y localizar uno o varios epicentros; abrir un registro por epicentro con "
                "un identificador único.",
                action="recognize",
            ),
            step(
                2,
                "Name an owner for each epicenter.",
                "Designar un responsable para cada epicentro.",
                checkpoint="unit_owner",
                due_hours=24,
            ),
            step(
                3,
                "Record a root-cause hypothesis (technical, human, process or structural); it is confirmed in SOP-03.",
                "Registrar una hipótesis de causa raíz (técnica, humana, de proceso o estructural); se confirma en el "
                "SOP-03.",
            ),
            step(
                4,
                "Record a provisional Sizing Matrix; where a value is unknown, record a minimum, likely and maximum "
                "band instead of a point value.",
                "Registrar una Matriz de Dimensionamiento provisional; si falta un valor, registrar una banda mínima, "
                "probable y máxima en lugar de un valor puntual.",
                action="provisional_size",
            ),
            step(
                5,
                "Note what expertise or data is missing to perceive the problem fully.",
                "Anotar qué experiencia o datos faltan para percibir el problema por completo.",
                decision=(
                    "If a safety-critical, regulatory or legal process is touched, apply the criticality floor "
                    "and go straight to a Deep Mode review (SOP-04, SOP-08).",
                    "Si se afecta un proceso crítico de seguridad, regulatorio o legal, aplicar el piso de "
                    "criticidad y pasar directamente a una revisión en Modo Deep (SOP-04, SOP-08).",
                ),
            ),
            step(
                6,
                "Launch initial actions, resources and timeline; continue with SOP-03.",
                "Emprender acciones iniciales, recursos y cronograma; continuar con el SOP-03.",
            ),
        ],
        "outputs": LL(
            [
                ("Epicenter record(s) with owner", "Registro(s) de epicentro con responsable"),
                ("Root-cause hypothesis", "Hipótesis de causa raíz"),
                ("Provisional sizing with ranges", "Dimensionamiento provisional con rangos"),
            ]
        ),
        "time_limits": L(
            "Record opened the same day; owner named within one business day of the trigger.",
            "Registro abierto el mismo día; responsable designado en un día hábil desde la activación.",
        ),
        "controls": LL(
            [
                (
                    "Time from trigger to named owner (Table 8.1)",
                    "Tiempo desde la activación hasta el responsable (Tabla 8.1)",
                ),
                ("Records with a named owner: target 100 %", "Registros con responsable designado: meta 100 %"),
            ]
        ),
        "running_case": L(
            "Two epicenters are opened: A (CMMS migration, technical hypothesis) and B (shift "
            "reorganization, structural hypothesis), each with a signed owner and a provisional sizing in ranges "
            "(likely composite B3, maximum B4).",
            "Se abren dos epicentros: A (migración del CMMS, hipótesis técnica) y B (reorganización de "
            "turnos, hipótesis estructural), cada uno con responsable firmado y un dimensionamiento provisional en "
            "rangos (compuesta probable B3, máxima B4).",
        ),
    },
    {
        "id": "SOP-03",
        "phase": "3",
        "sections": ["3.4"],
        "title": L(
            "Intake and independent root-cause confirmation", "Admisión y confirmación independiente de la causa raíz"
        ),
        "raci": {"R": ["analyst"], "A": ["reviewer"], "C": ["unit_owner"], "I": ["sponsor"]},
        "purpose": L(
            "Complete the eight-category intake so that sizing rests on documented evidence, and have an "
            "independent reviewer confirm the root-cause category.",
            "Completar la admisión de ocho categorías para que el dimensionamiento se apoye en evidencia "
            "documentada, y lograr que un revisor independiente confirme la categoría de causa raíz.",
        ),
        "scope": L(
            "Every epicenter record and every hybrid record.", "Todo registro de epicentro y todo registro híbrido."
        ),
        "trigger": L(
            "Completion of SOP-02, or a hybrid record opened in SOP-06.",
            "Cierre del SOP-02, o un registro híbrido abierto en el SOP-06.",
        ),
        "inputs": LL(
            [
                ("Epicenter record", "Registro del epicentro"),
                ("Intake questionnaire (Section 3.4)", "Cuestionario de admisión (Sección 3.4)"),
                ("Source data and documents", "Datos y documentos de origen"),
            ]
        ),
        "steps": [
            step(
                1,
                "Complete categories 1 to 8 in plain language. For each value record its evidence level "
                "(measured, documented, estimated, reported) and a confidence or a minimum–likely–maximum band.",
                "Completar las categorías 1 a 8 en lenguaje sencillo. Para cada valor, registrar su nivel de "
                "evidencia (medido, documentado, estimado, reportado) y una confianza o una banda mínima–probable–"
                "máxima.",
                action="intake",
            ),
            step(
                2,
                "State the cost denominator: the affected unit's current-year operating budget.",
                "Indicar el denominador del costo: el presupuesto operativo del año en curso de la unidad afectada.",
            ),
            step(
                3,
                "Classify the root cause by what would have to change to prevent recurrence, not by who made the error.",
                "Clasificar la causa raíz según lo que tendría que cambiar para evitar que se repita, no según quién "
                "cometió el error.",
            ),
            step(
                4,
                "Answer the reflective question “Which assumptions have not been verified?” and list them.",
                "Responder la pregunta reflexiva «¿Qué supuestos no se han verificado?» y listarlos.",
            ),
            step(
                5,
                "An independent second reviewer confirms or changes the root-cause category.",
                "Un segundo revisor independiente confirma o cambia la categoría de causa raíz.",
                checkpoint="reviewer",
                due_hours=24,
                decision=(
                    "If analyst and reviewer disagree, record both; the reviewer’s category applies and the case "
                    "feeds the inter-rater statistics of the pilot (SOP-12).",
                    "Si analista y revisor discrepan, registrar ambas categorías; aplica la del revisor y el caso "
                    "alimenta las estadísticas de concordancia del piloto (SOP-12).",
                ),
            ),
            step(
                6,
                "Check criticality (category 8) and flag the record if a critical process is touched.",
                "Verificar la criticidad (categoría 8) y marcar el registro si se afecta un proceso crítico.",
            ),
        ],
        "outputs": LL(
            [
                ("Completed intake with evidence levels", "Admisión completa con niveles de evidencia"),
                ("Assumption list", "Lista de supuestos"),
                ("Confirmed root cause with reviewer name", "Causa raíz confirmada con nombre del revisor"),
            ]
        ),
        "time_limits": L(
            "Intake within two business days of SOP-02; review within one business day after the intake.",
            "Admisión en dos días hábiles desde el SOP-02; revisión en un día hábil tras la admisión.",
        ),
        "controls": LL(
            [
                ("Values with an evidence level: target 100 %", "Valores con nivel de evidencia: meta 100 %"),
                ("Analyst–reviewer disagreement rate", "Tasa de discrepancia analista–revisor"),
            ]
        ),
        "running_case": L(
            "Intake A: technical cause, documented evidence (migration defect log); reviewer: a "
            "maintenance engineer independent of the migration team; assumption to verify: the "
            "parts-release interface was tested (it was not).",
            "Admisión A: causa técnica, evidencia documentada (registro de defectos de la migración); "
            "revisor: un ingeniero de mantenimiento independiente del equipo de migración; supuesto por "
            "verificar: la interfaz de liberación de repuestos se probó (no se probó).",
        ),
    },
    {
        "id": "SOP-04",
        "version": "1.1",
        "phase": "3",
        "sections": ["3.2", "3.3", "3.5"],
        "title": L("Sizing and escalation", "Dimensionamiento y escalación"),
        "raci": {"R": ["analyst"], "A": ["unit_owner"], "C": [], "I": ["sponsor"]},
        "purpose": L(
            "Convert raw values into base bands, a composite base band and an effective band using only the "
            "documented rules, and record every step.",
            "Convertir los valores brutos en bandas base, una banda base compuesta y una banda efectiva usando "
            "solo las reglas documentadas, y registrar cada paso.",
        ),
        "scope": L(
            "Every confirmed intake, including hybrid records.",
            "Toda admisión confirmada, incluidos los registros híbridos.",
        ),
        "trigger": L("A confirmed intake from SOP-03.", "Una admisión confirmada del SOP-03."),
        "inputs": LL(
            [
                ("Confirmed intake", "Admisión confirmada"),
                ("Archetype of the organizational unit", "Arquetipo de la unidad organizacional"),
                (
                    "Rule set: canonical or approved calibrated (SOP-05)",
                    "Conjunto de reglas: canónico o calibrado aprobado (SOP-05)",
                ),
            ]
        ),
        "steps": [
            step(
                1,
                "Band the five measures: Time and Cost on the archetype or calibrated table, Impact, Reach "
                "(Table 3.5) and Reversibility (rubric, Table 3.6). Boundaries are lower-inclusive.",
                "Asignar banda a las cinco medidas: Tiempo y Costo con la tabla del arquetipo o la calibrada, "
                "Impacto, Alcance (Tabla 3.5) y Reversibilidad (rúbrica, Tabla 3.6). Los límites son inclusivos "
                "por abajo.",
                action="size",
            ),
            step(
                2,
                "Composite base band = the highest base band (worst-of). Never sum or average bands.",
                "Banda base compuesta = la banda base más alta (la peor). Nunca sumar ni promediar bandas.",
            ),
            step(
                3,
                "If the composite is 3 or higher, apply the escalation step of Table 3.10 according to the "
                "confirmed root cause and its observable test.",
                "Si la compuesta es 3 o mayor, aplicar el paso de escalación de la Tabla 3.10 según la causa raíz "
                "confirmada y su prueba observable.",
                decision=(
                    "If only Secondary measures (Time, Cost) drive the composite, defer the escalation and "
                    "re-verify at 48 hours.",
                    "Si solo las medidas secundarias (Tiempo, Costo) determinan la compuesta, diferir la "
                    "escalación y reverificar a las 48 horas.",
                ),
                due_hours=48,
            ),
            step(
                4,
                "Apply the Primary Convergence Modifier (one more category) when two or more Primary measures are at "
                "Band 4 or higher.",
                "Aplicar el Modificador de Convergencia Primaria (una categoría más) cuando dos o más medidas primarias "
                "estén en Banda 4 o superior.",
            ),
            step(
                5,
                "Apply the criticality floor (at least 4; a safety event with potential for harm is 5). Cap at 5.",
                "Aplicar el piso de criticidad (al menos 4; un evento de seguridad con potencial de daño es 5). Tope en 5.",
            ),
            step(
                6,
                "Record base bands, each modifier and the effective band separately; never overwrite the base band. "
                "Continue with SOP-08.",
                "Registrar por separado las bandas base, cada modificador y la banda efectiva; nunca sobrescribir la "
                "banda base. Continuar con el SOP-08.",
            ),
        ],
        "outputs": LL(
            [
                ("Sizing record with full trace", "Registro de dimensionamiento con traza completa"),
                (
                    "Provenance: rule set identifier and digest",
                    "Procedencia: identificador y huella del conjunto de reglas",
                ),
            ]
        ),
        "time_limits": L(
            "Same day as the confirmed intake; deferred cases re-verified at 48 hours.",
            "El mismo día de la admisión confirmada; casos diferidos reverificados a las 48 horas.",
        ),
        "controls": LL(
            [
                ("Band calibration error (Table 8.1)", "Error de calibración de bandas (Tabla 8.1)"),
                (
                    "Sizings made with the canonical or an approved rule set: target 100 %",
                    "Dimensionamientos con el conjunto canónico o uno aprobado: meta 100 %",
                ),
            ]
        ),
        "running_case": L(
            "A: B3 B3 B3 B3 B2, composite 3, +1 technical, effective 4. B: composite 3, +1 structural, effective 4.",
            "A: B3 B3 B3 B3 B2, compuesta 3, +1 técnica, efectiva 4. B: compuesta 3, +1 estructural, efectiva 4.",
        ),
    },
    {
        "id": "SOP-05",
        "phase": "3",
        "sections": ["3.3"],
        "title": L("Statistical calibration and drift control", "Calibración estadística y control de deriva"),
        "raci": {"R": ["analyst"], "A": ["sponsor"], "C": ["unit_owner", "data_steward"], "I": []},
        "purpose": L(
            "Replace the archetype bands for Time and Cost with the unit’s own robust bands once enough routine "
            "data exist, without letting chronic disruption redefine what is normal.",
            "Sustituir las bandas del arquetipo para Tiempo y Costo por las bandas robustas propias de la "
            "unidad cuando haya suficientes datos rutinarios, sin permitir que la disrupción crónica redefina "
            "lo normal.",
        ),
        "scope": L("Time and Cost of each organizational unit.", "Tiempo y Costo de cada unidad organizacional."),
        "trigger": L(
            "Thirty or more routine observations available, the quarterly review, or a change of archetype.",
            "Treinta o más observaciones rutinarias disponibles, la revisión trimestral o un cambio de arquetipo.",
        ),
        "inputs": LL(
            [
                ("Routine observations over a rolling window", "Observaciones rutinarias en una ventana móvil"),
                ("Current archetype table", "Tabla del arquetipo vigente"),
            ]
        ),
        "steps": [
            step(
                1,
                "Extract routine observations; exclude values at Band 4 or higher on the archetype table and "
                "zero values.",
                "Extraer las observaciones rutinarias; excluir los valores en Banda 4 o superior según la tabla del "
                "arquetipo y los valores cero.",
                action="calibrate",
            ),
            step(
                2,
                "Check the sample size.",
                "Verificar el tamaño de la muestra.",
                decision=(
                    "Fewer than 30 routine observations: the archetype table still governs; stop here.",
                    "Menos de 30 observaciones rutinarias: sigue rigiendo la tabla del arquetipo; detenerse aquí.",
                ),
            ),
            step(
                3,
                "Log-transform; compute the median and the MAD scaled by 1.4826; set boundaries at robust z 0.5, "
                "1, 2 and 3 (lower-inclusive).",
                "Transformar a logaritmos; calcular la mediana y la MAD escalada por 1,4826; fijar los límites en z "
                "robusto 0,5, 1, 2 y 3 (inclusivos por abajo).",
            ),
            step(
                4,
                "Drift guard: raise an alert if the calibrated lower boundary of Band 3 exceeds the archetype’s by "
                "more than 50 %.",
                "Control de deriva: emitir una alerta si el límite inferior calibrado de la Banda 3 supera al del "
                "arquetipo en más de 50 %.",
            ),
            step(
                5,
                "The sponsor approves adoption of the calibrated table (mandatory review when a drift alert exists).",
                "El patrocinador aprueba la adopción de la tabla calibrada (revisión obligatoria si hay alerta de deriva).",
                checkpoint="sponsor",
                checkpoint_if="calibration_available",
            ),
            step(
                6,
                "Publish the calibrated rule set with a new version and digest; its results are marked non-canonical.",
                "Publicar el conjunto de reglas calibrado con nueva versión y huella; sus resultados quedan marcados "
                "como no canónicos.",
            ),
        ],
        "outputs": LL(
            [
                (
                    "Calibration report: sample size, exclusions, boundaries, drift flag",
                    "Informe de calibración: tamaño de muestra, exclusiones, límites, alerta de deriva",
                ),
                ("Approved calibrated rule set", "Conjunto de reglas calibrado aprobado"),
            ]
        ),
        "time_limits": L(
            "Quarterly, or at any change of archetype.", "Trimestral, o ante cualquier cambio de arquetipo."
        ),
        "controls": LL(
            [
                ("Drift alerts raised and resolved", "Alertas de deriva emitidas y resueltas"),
                ("Units on calibrated tables", "Unidades con tablas calibradas"),
            ]
        ),
        "running_case": L(
            "The depot has fewer than 30 routine weekly observations, so the archetype table governs.",
            "El depósito tiene menos de 30 observaciones semanales rutinarias, por lo que rige la tabla del arquetipo.",
        ),
    },
    {
        "id": "SOP-06",
        "version": "1.1",
        "phase": "3",
        "sections": ["5.2", "5.3", "5.4"],
        "title": L("Collision test and hybrid record", "Prueba de colisión y registro del problema híbrido"),
        "raci": {"R": ["analyst"], "A": ["sponsor"], "C": ["unit_owner"], "I": ["data_steward"]},
        "purpose": L(
            "Decide with four explicit criteria whether two live problems have collided and, if so, open, "
            "size and own the hybrid as a problem in its own right.",
            "Decidir con cuatro criterios explícitos si dos problemas activos han colisionado y, en ese caso, "
            "abrir, dimensionar y asignar un responsable al problema híbrido como un problema propio.",
        ),
        "scope": L(
            "Every pair of waves active in the same observation window.",
            "Todo par de ondas activas en la misma ventana de observación.",
        ),
        "trigger": L(
            "Two or more sized waves active in the same observation window.",
            "Dos o más ondas dimensionadas activas en la misma ventana de observación.",
        ),
        "inputs": LL(
            [
                ("Sizing records of the waves (SOP-04)", "Registros de dimensionamiento de las ondas (SOP-04)"),
                ("Zone maps: direct, adjacent, peripheral", "Mapas de zonas: directa, adyacente, periférica"),
                (
                    "Shared resources, decisions, interfaces and hand-offs",
                    "Recursos, decisiones, interfaces y traspasos compartidos",
                ),
            ]
        ),
        "steps": [
            step(
                1,
                "Set the observation window (default: two cycles of the slower monitoring cadence) and record it.",
                "Fijar la ventana de observación (por defecto: dos ciclos de la cadencia de monitoreo más lenta) y "
                "registrarla.",
            ),
            step(
                2,
                "Apply the four criteria to each pair: (1) both waves active at the same time within the window; "
                "(2) direct or adjacent zones share a team, process, system or hand-off; (3) on base bands, both "
                "reach a Primary measure at 3+ or a Secondary at 4+; (4) the waves depend on or compete for the "
                "same resource, decision, interface or hand-off.",
                "Aplicar los cuatro criterios a cada par: (1) ambas ondas activas al mismo tiempo dentro de la "
                "ventana; (2) las zonas directas o adyacentes comparten un equipo, proceso, sistema o traspaso; "
                "(3) sobre bandas base, ambas alcanzan una medida primaria en 3+ o una secundaria en 4+; (4) las ondas "
                "dependen de, o compiten por, el mismo recurso, decisión, interfaz o traspaso.",
                action="collide",
            ),
            step(
                3,
                "Classify the outcome.",
                "Clasificar el resultado.",
                decision=(
                    "All four criteria: collision. Criteria 1–3 without interaction: co-occurrence (log). "
                    "Overlap only in peripheral zones: watch. Three or more waves sharing a zone: cluster record.",
                    "Los cuatro criterios: colisión. Criterios 1–3 sin interacción: coocurrencia (registrar). "
                    "Solapamiento solo en zonas periféricas: vigilancia. Tres o más ondas en una zona: registro "
                    "de clúster.",
                ),
            ),
            step(
                4,
                "Classify the interference: constructive opens a hybrid; destructive is recorded as a mitigating "
                "interaction and used when sequencing fixes; neutral is logged only.",
                "Clasificar la interferencia: la constructiva abre un híbrido; la destructiva se registra como "
                "interacción mitigadora y se usa al secuenciar soluciones; la neutra solo se registra.",
            ),
            step(
                5,
                "Open a new hybrid record without modifying either parent; reclassify its root cause by asking "
                "“What absence or design would have prevented this overlap or made it harmless?” (Table 5.3).",
                "Abrir un nuevo registro híbrido sin modificar a ninguno de los problemas de origen; reclasificar su causa "
                "raíz preguntando «¿Qué ausencia o diseño habría evitado este solapamiento o lo habría hecho "
                "inofensivo?» (Tabla 5.3).",
                action="open_hybrid",
            ),
            step(
                6,
                "The sponsor names the owner of the hybrid at once.",
                "El patrocinador designa de inmediato al responsable del híbrido.",
                checkpoint="sponsor",
                due_hours=8,
            ),
            step(
                7,
                "Size the hybrid independently (SOP-04) and select its mode (SOP-08).",
                "Dimensionar el híbrido de forma independiente (SOP-04) y seleccionar su modo (SOP-08).",
            ),
        ],
        "outputs": LL(
            [
                (
                    "Collision assessment in the format of Table 5.4",
                    "Evaluación de colisión en el formato de la Tabla 5.4",
                ),
                (
                    "Hybrid record: parents, interference type, reclassified root cause, owner, sizing",
                    "Registro híbrido: problemas de origen, tipo de interferencia, causa raíz reclasificada, responsable, dimensionamiento",
                ),
            ]
        ),
        "time_limits": L(
            "Collision test within one business day of the second wave’s sizing; hybrid owner named the same day.",
            "Prueba de colisión en un día hábil desde el dimensionamiento de la segunda onda; responsable "
            "del híbrido designado el mismo día.",
        ),
        "controls": LL(
            [
                (
                    "Collision precision and recall (Table 8.1)",
                    "Precisión y exhaustividad de las colisiones (Tabla 8.1)",
                ),
                (
                    "Hybrids with an owner named the same day: target 100 %",
                    "Híbridos con responsable el mismo día: meta 100 %",
                ),
            ]
        ),
        "running_case": L(
            "A and B meet all four criteria: the CMMS routes approvals to a role the reorganization "
            "removed. Hybrid C is opened with a Process root cause and reaches effective band 5.",
            "A y B cumplen los cuatro criterios: el CMMS envía las aprobaciones a un rol que la "
            "reorganización eliminó. Se abre el híbrido C con causa raíz de Proceso y alcanza la banda "
            "efectiva 5.",
        ),
    },
    {
        "id": "SOP-07",
        "phase": "3",
        "sections": ["4.1", "4.2", "4.3"],
        "title": L("Propagation analysis and Phase 3 matrices", "Análisis de propagación y matrices de la Fase 3"),
        "raci": {"R": ["analyst"], "A": ["unit_owner"], "C": ["data_steward"], "I": ["sponsor"]},
        "purpose": L(
            "Show how each wave propagates, decide whether to dampen or amplify it, and rank the causes to address first.",
            "Mostrar cómo se propaga cada onda, decidir si amortiguarla o amplificarla y priorizar las causas que "
            "deben abordarse primero.",
        ),
        "scope": L("Every wave in Deep Mode and every hybrid.", "Toda onda en Modo Deep y todo híbrido."),
        "trigger": L(
            "Entry into Deep Mode or a confirmed collision.", "Entrada en Modo Deep o una colisión confirmada."
        ),
        "inputs": LL(
            [
                ("Sizing and zone maps", "Dimensionamiento y mapas de zonas"),
                ("Candidate causes and observed effects", "Causas candidatas y efectos observados"),
                ("Paired observations, if 30 or more exist", "Observaciones pareadas, si existen 30 o más"),
            ]
        ),
        "steps": [
            step(
                1,
                "Map the wave by zone: direct, adjacent and peripheral.",
                "Mapear la onda por zonas: directa, adyacente y periférica.",
            ),
            step(
                2,
                "Build the Impact Matrix (Time, Cost and Impact bands per zone).",
                "Construir la Matriz de Impacto (bandas de Tiempo, Costo e Impacto por zona).",
                action="matrices",
            ),
            step(
                3,
                "Apply the resonance-control guide (Table 4.1).",
                "Aplicar la guía de control de resonancia (Tabla 4.1).",
                decision=(
                    "Amplitude decays outward and no new unit or external party joins: contained, monitor. "
                    "Otherwise: resonating; dampen it (isolate the shared hand-off, establish an interim rule, "
                    "name an owner, shorten the review cycle).",
                    "La amplitud decae hacia afuera y no se suma ninguna unidad ni parte externa: contenida, "
                    "monitorear. Si no: en resonancia; amortiguarla (aislar el traspaso compartido, establecer una "
                    "regla provisional, designar responsable, acortar el ciclo de revisión).",
                ),
            ),
            step(
                4,
                "Build the Cause-Effect Matrix (0, 1, 3, 9) and rank the causes; break ties by controllability.",
                "Construir la Matriz Causa-Efecto (0, 1, 3, 9) y priorizar las causas; desempatar por controlabilidad.",
            ),
            step(
                5,
                "Use the Correlation Matrix (Spearman) only with 30 or more paired observations; otherwise keep it qualitative.",
                "Usar la Matriz de Correlación (Spearman) solo con 30 o más observaciones pareadas; si no, mantenerla "
                "cualitativa.",
            ),
            step(
                6,
                "Log propagation delay, inter-wave interval, drag lines and the variability reading (six or more "
                "occurrences).",
                "Registrar el retardo de propagación, el intervalo entre ondas, las líneas de arrastre y la lectura de "
                "variabilidad (seis o más ocurrencias).",
            ),
        ],
        "outputs": LL(
            [
                ("Impact Matrix and wave state", "Matriz de Impacto y estado de la onda"),
                ("Ranked causes", "Causas priorizadas"),
                ("Propagation log", "Bitácora de propagación"),
            ]
        ),
        "time_limits": L(
            "Within two business days of entering Deep Mode or confirming a collision.",
            "En dos días hábiles desde la entrada en Modo Deep o la confirmación de una colisión.",
        ),
        "controls": LL([("Recurrence rate (Table 8.1)", "Tasa de recurrencia (Tabla 8.1)")]),
        "running_case": L(
            "C is resonating because the fleet operator, an external party, joined. The top cause is "
            "“No interim approval rule during the transition” (27).",
            "C está en resonancia porque se sumó el operador de la flota, una parte externa. La causa "
            "principal es «No hay regla provisional de aprobación durante la transición» (27).",
        ),
    },
    {
        "id": "SOP-08",
        "phase": "3",
        "sections": ["6", "7"],
        "title": L("Mode selection and audited override", "Selección de modo y anulación auditada"),
        "raci": {"R": ["analyst"], "A": ["sponsor"], "C": ["unit_owner"], "I": []},
        "purpose": L(
            "Keep the analytical effort proportional to the problem: Light Mode by default, Deep Mode when the "
            "rules require it, and every override on record.",
            "Mantener el esfuerzo analítico proporcional al problema: Modo Light por defecto, Modo Deep cuando "
            "las reglas lo exigen, y toda anulación registrada.",
        ),
        "scope": L("Every sized record.", "Todo registro dimensionado."),
        "trigger": L("A completed sizing (SOP-04).", "Un dimensionamiento completado (SOP-04)."),
        "inputs": LL(
            [
                ("Sizing record", "Registro de dimensionamiento"),
                ("Collision outcome, if any", "Resultado de colisión, si existe"),
            ]
        ),
        "steps": [
            step(
                1,
                "Apply the automatic Deep trigger: effective band 4+, Reach or Reversibility base band 4+, "
                "criticality flag, or a detected collision.",
                "Aplicar el disparador automático del Modo Deep: banda efectiva 4+, banda base de Alcance o "
                "Reversibilidad 4+, marca de criticidad o colisión detectada.",
                action="mode",
            ),
            step(
                2,
                "Show the Light Mode dashboard: a traffic light per measure, one composite flag and a one-line reason.",
                "Mostrar el tablero del Modo Light: un semáforo por medida, una señal compuesta y una razón de una línea.",
            ),
            step(
                3,
                "If the user wants the other mode, record an override request with its reason.",
                "Si el usuario quiere el otro modo, registrar una solicitud de anulación con su razón.",
                decision=(
                    "An override that contradicts the recommendation needs sponsor approval; the criticality "
                    "floor can never be overridden down to Light Mode.",
                    "Una anulación contraria a la recomendación requiere aprobación del patrocinador; el piso de "
                    "criticidad nunca puede anularse para bajar al Modo Light.",
                ),
            ),
            step(
                4,
                "The sponsor approves or rejects the override.",
                "El patrocinador aprueba o rechaza la anulación.",
                checkpoint="sponsor",
                checkpoint_if="override_requested",
            ),
            step(
                5,
                "At closure, review whether each override was correct.",
                "Al cierre, revisar si cada anulación fue correcta.",
            ),
        ],
        "outputs": LL(
            [
                ("Mode decision with reasons", "Decisión de modo con sus razones"),
                ("Override log", "Bitácora de anulaciones"),
            ]
        ),
        "time_limits": L("Immediately after sizing.", "Inmediatamente después del dimensionamiento."),
        "controls": LL(
            [
                (
                    "Framework overhead: analyst-hours per case and mode (Table 8.1)",
                    "Carga del marco: horas de analista por caso y modo (Tabla 8.1)",
                ),
                ("Overrides later judged incorrect", "Anulaciones juzgadas incorrectas al cierre"),
            ]
        ),
        "running_case": L(
            "A and B go to Deep Mode (effective band 4); C opens directly in Deep Mode (band 5 and a collision).",
            "A y B pasan al Modo Deep (banda efectiva 4); C se abre directamente en Modo Deep (banda 5 y colisión).",
        ),
    },
    {
        "id": "SOP-09",
        "phase": "4",
        "sections": ["4.2", "8"],
        "title": L("Response, congruence and closure", "Respuesta, congruencia y cierre"),
        "raci": {"R": ["unit_owner"], "A": ["sponsor"], "C": ["analyst"], "I": ["data_steward"]},
        "purpose": L(
            "Match the response to the effective band, carry out and verify the corrective actions, and close "
            "the case with a comparable Phase 4 output.",
            "Ajustar la respuesta a la banda efectiva, ejecutar y verificar las acciones correctivas y cerrar "
            "el caso con una salida comparable de la Fase 4.",
        ),
        "scope": L("Every sized record.", "Todo registro dimensionado."),
        "trigger": L("A mode decision (SOP-08).", "Una decisión de modo (SOP-08)."),
        "inputs": LL(
            [
                ("Effective band", "Banda efectiva"),
                ("Current response tier", "Nivel de respuesta actual"),
                ("Matrices and ranked causes (SOP-07)", "Matrices y causas priorizadas (SOP-07)"),
            ]
        ),
        "steps": [
            step(
                1,
                "Look up the minimum response and review cadence for the effective band (Table 4.2).",
                "Consultar la respuesta mínima y la cadencia de revisión para la banda efectiva (Tabla 4.2).",
                action="respond",
            ),
            step(
                2,
                "Compare the response actually committed.",
                "Comparar la respuesta realmente comprometida.",
                decision=(
                    "Below the required tier: under-reaction, escalate within one business day. Two or more "
                    "tiers above: over-reaction, release resources.",
                    "Por debajo del nivel requerido: subreacción, escalar en un día hábil. Dos o más "
                    "niveles por encima: sobrerreacción, liberar recursos.",
                ),
                due_hours=24,
            ),
            step(
                3,
                "Execute the corrective actions, each with an owner and a date; review at the cadence of the tier.",
                "Ejecutar las acciones correctivas, cada una con responsable y fecha; revisar a la cadencia del nivel.",
            ),
            step(
                4,
                "Produce the Phase 4 output: observed scenario, expected, best and worst case with bands, "
                "consequences, and recommendations with owner and date.",
                "Elaborar la salida de la Fase 4: escenario observado, caso esperado, mejor y peor con sus bandas, "
                "consecuencias, y recomendaciones con responsable y fecha.",
            ),
            step(
                5,
                "Close when the corrective actions are verified; record the realized outcome and the band implied by "
                "the realized time and cost.",
                "Cerrar cuando se verifiquen las acciones correctivas; registrar el resultado real y la banda implícita "
                "en el tiempo y el costo reales.",
                action="close",
            ),
            step(6, "The sponsor approves the closure.", "El patrocinador aprueba el cierre.", checkpoint="sponsor"),
        ],
        "outputs": LL(
            [
                ("Congruence verdict", "Veredicto de congruencia"),
                ("Phase 4 report", "Informe de la Fase 4"),
                ("Closure record with realized band", "Registro de cierre con banda real"),
            ]
        ),
        "time_limits": L(
            "Congruence check the same day as the mode decision; reviews at the cadence of the tier.",
            "Verificación de congruencia el mismo día de la decisión de modo; revisiones a la cadencia del nivel.",
        ),
        "controls": LL(
            [
                ("Time to resolution by band (Table 8.1)", "Tiempo de resolución por banda (Tabla 8.1)"),
                ("Cases closed with a realized band: target 100 %", "Casos cerrados con banda real: meta 100 %"),
            ]
        ),
        "running_case": L(
            "C is handled at tier 2 against a required tier 5: under-reaction. An interim approval rule "
            "is in place on day 2; C closes when the CMMS routing is fixed and the approval role is "
            "reassigned.",
            "C se gestiona en el nivel 2 frente a un nivel requerido 5: subreacción. El día 2 "
            "se establece una regla provisional de aprobación; C se cierra cuando se corrige el enrutamiento "
            "del CMMS y se reasigna el rol de aprobación.",
        ),
    },
    {
        "id": "SOP-10",
        "version": "1.2",
        "phase": "4",
        "sections": ["9", "12.4"],
        "title": L("Historical database and validation loop", "Base de datos histórica y ciclo de validación"),
        "raci": {"R": ["data_steward"], "A": ["data_steward"], "C": ["analyst"], "I": ["sponsor"]},
        "purpose": L(
            "Turn every closed case into evidence: archive it, link it to similar cases and test the bands "
            "against what actually happened.",
            "Convertir cada caso cerrado en evidencia: archivarlo, vincularlo con casos similares y contrastar "
            "las bandas con lo que realmente ocurrió.",
        ),
        "scope": L(
            "Every closed record, including hybrids and clusters.",
            "Todo registro cerrado, incluidos híbridos y clústeres.",
        ),
        "trigger": L("A closure approved in SOP-09.", "Un cierre aprobado en el SOP-09."),
        "inputs": LL(
            [
                ("Closed records", "Registros cerrados"),
                ("Record schema (Section 9)", "Esquema de registro (Sección 9)"),
            ]
        ),
        "steps": [
            step(
                1,
                "Archive each closed record with the full schema, linking hybrids to their parents.",
                "Archivar cada registro cerrado con el esquema completo, vinculando los híbridos con sus problemas de origen.",
                action="history",
            ),
            step(
                2,
                "Retrieve the two or three most similar past events by root cause, archetype and magnitude.",
                "Mostrar los dos o tres eventos pasados más similares por causa raíz, arquetipo y magnitud.",
            ),
            step(
                3,
                "Compare each predicted effective band with the band implied by the realized outcome, together with "
                "the response applied.",
                "Comparar cada banda efectiva predicha con la banda implícita en el resultado real, junto con la "
                "respuesta aplicada.",
            ),
            step(
                4,
                "Capture the lesson learned: pattern, what worked, taxonomy tags and evidence; the data steward reviews "
                "it and the sponsor approves it, neither of them being its author (12.4).",
                "Registrar la lección aprendida: patrón, lo que funcionó, etiquetas de la taxonomía y evidencia; el "
                "custodio de datos la revisa y el patrocinador la aprueba, sin que ninguno sea su autor (12.4).",
                checkpoint="sponsor",
            ),
            step(
                5,
                "Decide on recalibration.",
                "Decidir sobre la recalibración.",
                decision=(
                    "Recalibrate only after 30 or more closed events per archetype, and only through sponsor "
                    "approval (SOP-05).",
                    "Recalibrar solo con 30 o más eventos cerrados por arquetipo, y solo con aprobación del "
                    "patrocinador (SOP-05).",
                ),
            ),
            step(
                6,
                "Run the Historical Correlation Sub-Matrix (Spearman, 30+ records per pair, Benjamini–Hochberg); "
                "pairs with |ρ| above 0.6 become proposed rules, never automatic ones.",
                "Ejecutar la Submatriz de Correlación Histórica (Spearman, 30+ registros por par, Benjamini–Hochberg); "
                "los pares con |ρ| mayor que 0,6 se convierten en reglas propuestas, nunca automáticas.",
            ),
            step(
                7,
                "Apply retention: rolling window for routine data; Band 5, safety and collision records are exempt.",
                "Aplicar la retención: ventana móvil para datos rutinarios; los registros de Banda 5, de seguridad y de "
                "colisión quedan exentos.",
            ),
            step(
                8,
                "Confirm compliance with data-protection and records-retention rules.",
                "Confirmar el cumplimiento de las normas de protección de datos y conservación de registros.",
                checkpoint="data_steward",
            ),
        ],
        "outputs": LL(
            [
                ("Archived, linked records", "Registros archivados y vinculados"),
                ("Validation report", "Informe de validación"),
                (
                    "Approved lesson learned, linked to its records",
                    "Lección aprendida aprobada, vinculada a sus registros",
                ),
            ]
        ),
        "time_limits": L(
            "Within five business days of closure; validation reviewed quarterly.",
            "En cinco días hábiles desde el cierre; validación revisada trimestralmente.",
        ),
        "controls": LL(
            [
                ("Band calibration error (Table 8.1)", "Error de calibración de bandas (Tabla 8.1)"),
                (
                    "Records complete against the schema: target 100 %",
                    "Registros completos según el esquema: meta 100 %",
                ),
                ("Lesson reuse (Table 8.1)", "Reutilización de lecciones (Tabla 8.1)"),
            ]
        ),
        "running_case": L(
            "A, B and C are archived as three linked records; C is typed “constructive interference”. "
            "With three closed events, no recalibration is allowed. The lesson of hybrid C (an approval role removed while "
            "the CMMS still routes approvals to it) is captured, reviewed and approved.",
            "A, B y C se archivan como tres registros vinculados; C se tipifica como «interferencia "
            "constructiva». Con tres eventos cerrados no se permite recalibrar. La lección del híbrido C (un rol de aprobación eliminado "
            "mientras el CMMS sigue enviándole aprobaciones) se registra, se revisa y se aprueba.",
        ),
    },
    {
        "id": "SOP-11",
        "phase": "1",
        "sections": ["11.3"],
        "title": L(
            "Pre-collision screening at change approval", "Cribado previo a la colisión en la aprobación de cambios"
        ),
        "raci": {"R": ["analyst"], "A": ["sponsor"], "C": ["unit_owner"], "I": []},
        "purpose": L(
            "Use the collision criteria before any problem exists: find planned changes that would share a "
            "hand-off and settle ownership before go-live.",
            "Usar los criterios de colisión antes de que exista un problema: encontrar cambios planificados que "
            "compartirían un traspaso y resolver la responsabilidad antes de la puesta en marcha.",
        ),
        "scope": L("Every change submitted to change control.", "Todo cambio presentado al control de cambios."),
        "trigger": L(
            "Two or more changes scheduled in overlapping windows.",
            "Dos o más cambios programados en ventanas superpuestas.",
        ),
        "inputs": LL(
            [
                ("Planned changes with windows", "Cambios planificados con sus ventanas"),
                (
                    "Affected units, systems, hand-offs and approval roles",
                    "Unidades, sistemas, traspasos y roles de aprobación afectados",
                ),
            ]
        ),
        "steps": [
            step(
                1,
                "List the planned changes with their windows, affected units, systems, hand-offs and approval roles.",
                "Listar los cambios planificados con sus ventanas, unidades, sistemas, traspasos y roles de aprobación "
                "afectados.",
            ),
            step(
                2,
                "Apply collision criteria 2 (shared zone) and 4 (interaction) to every pair.",
                "Aplicar los criterios de colisión 2 (zona compartida) y 4 (interacción) a cada par.",
                action="screen",
            ),
            step(
                3,
                "Decide.",
                "Decidir.",
                decision=(
                    "Both criteria true: an interaction review is mandatory before go-live. Otherwise: standard "
                    "change control.",
                    "Ambos criterios verdaderos: revisión de interacción obligatoria antes de la puesta en "
                    "marcha. Si no: control de cambios estándar.",
                ),
            ),
            step(
                4,
                "Hold the interaction review: map the shared hand-offs, name an owner for each, agree an interim rule.",
                "Realizar la revisión de interacción: mapear los traspasos compartidos, designar un responsable para "
                "cada uno y acordar una regla provisional.",
                checkpoint="sponsor",
                due_hours=120,
            ),
            step(
                5,
                "Record the outcome in the change record; screen again if the schedule changes.",
                "Registrar el resultado en el registro del cambio; volver a cribar si cambia el calendario.",
            ),
        ],
        "outputs": LL(
            [
                ("Screening record", "Registro de cribado"),
                (
                    "Interaction review minutes, owners and interim rules",
                    "Acta de la revisión de interacción, responsables y reglas provisionales",
                ),
            ]
        ),
        "time_limits": L(
            "Before change approval, and no later than five business days before go-live.",
            "Antes de aprobar el cambio, y a más tardar cinco días hábiles antes de la puesta en marcha.",
        ),
        "controls": LL(
            [
                (
                    "Screened pairs flagged and hybrids later observed",
                    "Pares cribados marcados e híbridos observados después",
                )
            ]
        ),
        "running_case": L(
            "Screening A (CMMS cutover) and B (reorganization) at approval would have flagged the shared "
            "parts-release hand-off and revealed the missing approval owner before go-live.",
            "Cribar A (puesta en marcha del CMMS) y B (reorganización) en la aprobación habría marcado el "
            "traspaso compartido de liberación de repuestos y revelado la falta de responsable de "
            "aprobación antes de la puesta en marcha.",
        ),
    },
    {
        "id": "SOP-12",
        "phase": "validation",
        "sections": ["13", "14"],
        "title": L("Retrospective pilot validation", "Validación mediante piloto retrospectivo"),
        "raci": {"R": ["analyst"], "A": ["sponsor"], "C": ["reviewer"], "I": ["unit_owner"]},
        "purpose": L(
            "Produce the minimum evidence needed to decide whether the framework works in the organization.",
            "Producir la evidencia mínima necesaria para decidir si el marco funciona en la organización.",
        ),
        "scope": L(
            "One pilot per organization before routine adoption.",
            "Un piloto por organización antes de la adopción rutinaria.",
        ),
        "trigger": L("Decision to evaluate the framework.", "Decisión de evaluar el marco."),
        "inputs": LL(
            [
                (
                    "10 to 15 closed incidents from the last 24 months",
                    "10 a 15 incidentes cerrados de los últimos 24 meses",
                ),
                ("Two analysts and a blind expert panel", "Dos analistas y un panel ciego de expertos"),
            ]
        ),
        "steps": [
            step(
                1,
                "Select 10 to 15 closed incidents, including at least three suspected hybrids and three isolated problems.",
                "Seleccionar 10 a 15 incidentes cerrados, con al menos tres híbridos presuntos y tres problemas aislados.",
            ),
            step(
                2,
                "Reconstruct each intake using only the information available at the detection date.",
                "Reconstruir cada admisión usando solo la información disponible en la fecha de detección.",
            ),
            step(
                3,
                "Have two analysts size every case independently.",
                "Encargar a dos analistas que dimensionen cada caso de forma independiente.",
            ),
            step(
                4,
                "Compute the weighted kappa on effective bands and the share of cases within one band of the realized outcome.",
                "Calcular el kappa ponderado sobre las bandas efectivas y la proporción de casos a una banda o menos del "
                "resultado real.",
                action="pilot",
            ),
            step(
                5,
                "Apply the collision criteria to every concurrent pair and compare with the blind expert review "
                "(precision and recall).",
                "Aplicar los criterios de colisión a cada par concurrente y comparar con la revisión ciega de expertos "
                "(precisión y exhaustividad).",
            ),
            step(6, "Record analyst-hours per case and mode.", "Registrar las horas de analista por caso y modo."),
            step(
                7,
                "Compare with the acceptance targets and decide: adopt, revise or stop.",
                "Comparar con las metas de aceptación y decidir: adoptar, revisar o detener.",
                checkpoint="sponsor",
                decision=(
                    "Targets: weighted kappa 0.6 or higher; 80 % or more within one band; collision precision "
                    "0.6 and recall 0.7 or higher.",
                    "Metas: kappa ponderado de 0,6 o más; 80 % o más a una banda o menos; precisión de colisiones "
                    "de 0,6 y exhaustividad de 0,7 o más.",
                ),
            ),
        ],
        "outputs": LL(
            [
                (
                    "Pilot report against the targets of Table 13.1",
                    "Informe del piloto frente a las metas de la Tabla 13.1",
                ),
                (
                    "Data for the contribution assessment (Section 14)",
                    "Datos para la evaluación de la contribución (Sección 14)",
                ),
            ]
        ),
        "time_limits": L("Typically six to ten weeks.", "Normalmente de seis a diez semanas."),
        "controls": LL([("All metrics of Table 13.1", "Todas las métricas de la Tabla 13.1")]),
        "running_case": L(
            "The software demonstrates the calculation on a synthetic sample of 12 cases; the numbers are "
            "illustrative, not evidence.",
            "El software demuestra el cálculo con una muestra sintética de 12 casos; las cifras son "
            "ilustrativas, no evidencia.",
        ),
    },
    {
        "id": "SOP-13",
        "version": "1.2",
        "phase": "governance",
        "sections": ["12.3", "12.8"],
        "title": L(
            "Governed enabling of AI assistance and comparison with human control",
            "Habilitación controlada de la asistencia de IA y comparación con el control humano",
        ),
        "raci": {"R": ["governance_officer"], "A": ["sponsor"], "C": ["data_steward", "analyst"], "I": ["unit_owner"]},
        "purpose": L(
            "Allow AI proposals only under governance, keep human control as the default and measure AI patterns "
            "against human control before any assisted use.",
            "Permitir propuestas de IA solo bajo gobernanza, mantener el control humano como opción predeterminada y "
            "medir los patrones de la IA frente al control humano antes de cualquier uso asistido.",
        ),
        "scope": L(
            "Any organization that considers AI assistance at one or more stages; AI is off until this procedure "
            "enables it.",
            "Toda organización que considere la asistencia de IA en una o más etapas; la IA está desactivada hasta "
            "que este procedimiento la habilita.",
        ),
        "trigger": L(
            "A request to compare or use AI assistance; the expiry of an enabled period.",
            "Una solicitud para comparar o usar la asistencia de IA; el vencimiento de un periodo habilitado.",
        ),
        "inputs": LL(
            [
                ("Stages requested and reason", "Etapas solicitadas y motivo"),
                (
                    "Harness version (system prompt and constraints)",
                    "Versión del harness (instrucciones y restricciones)",
                ),
                (
                    "Reference cases (running case and counterexamples)",
                    "Casos de referencia (caso guía y contraejemplos)",
                ),
            ]
        ),
        "steps": [
            step(
                1,
                "Confirm that AI is off for the organization and record why it is requested and for which stages.",
                "Confirmar que la IA está desactivada en la organización y registrar por qué se solicita y para qué etapas.",
            ),
            step(
                2,
                "Obtain the configuration decision of the three validating instances (governing body, highest executive "
                "authority and highest technology lead, who first consults the legal, operations and finance "
                "representatives): the highest level of automation per task and the highest feed mode, recorded in "
                "the minutes with the three signatures (Section 12.8). Without it, AI stays off.",
                "Obtener la decisión de configuración de las tres instancias validadoras (órgano de gobierno, máxima "
                "autoridad ejecutiva y máximo responsable de tecnología, que antes consulta a los representantes "
                "legal, de operaciones y de finanzas): el nivel máximo de automatización por tarea y el modo máximo de "
                "alimentación, en acta con las tres firmas (12.8). Sin ella, la IA sigue desactivada.",
                checkpoint="sponsor",
            ),
            step(
                3,
                "Register the harness version and evaluate it on the reference cases; record the evaluation.",
                "Registrar la versión del harness y evaluarla con los casos de referencia; registrar la evaluación.",
                decision=(
                    "Adopt a harness only if no metric is worse and at least one is better.",
                    "Adoptar un harness solo si ninguna métrica empeora y al menos una mejora.",
                ),
            ),
            step(
                4,
                "Approve the harness; the approver is not its proposer.",
                "Aprobar el harness; quien lo aprueba no es quien lo propuso.",
                checkpoint="sponsor",
            ),
            step(
                5,
                "Enable shadow mode for the named stages for at most 90 days: the governance and security officer enables "
                "it and the sponsor approves.",
                "Habilitar el modo sombra para las etapas indicadas durante 90 días como máximo: lo habilita el "
                "responsable de gobernanza y seguridad, y lo aprueba el patrocinador.",
                checkpoint="sponsor",
            ),
            step(
                6,
                "At each closure, score the proposals by task against the human decisions and the confirmed outcome "
                "(realized band, confirmed root cause); in assisted mode, keep the blind sample (Section 12.8).",
                "En cada cierre, contrastar por tarea las propuestas con las decisiones humanas y con el resultado "
                "confirmado (banda realizada, causa raíz confirmada); en el modo asistido, mantener la muestra ciega "
                "(12.8).",
            ),
            step(
                7,
                "At the end of the period, issue the comparison report by task: agreement, weighted kappa, accuracy "
                "of each side on confirmed outcomes, automation-bias gap, dependencies found by one side only and "
                "process metrics, each with its sample size and 95 % interval; present it to the three validating "
                "instances (governing body, chief executive and technology lead, who consults the legal, operations "
                "and finance representatives).",
                "Al terminar el periodo, emitir el informe de comparación por tarea: concordancia, kappa ponderado, "
                "acierto de cada parte sobre resultados confirmados, brecha de sesgo de automatización, dependencias "
                "que solo encontró una de las partes y métricas del proceso, cada una con su muestra y su intervalo "
                "del 95 %; presentarlo a las tres instancias validadoras (órgano de gobierno, máxima autoridad "
                "ejecutiva y máximo responsable de tecnología, que consulta a los representantes legal, de "
                "operaciones y de finanzas).",
                decision=(
                    "Stay off, repeat shadow mode, or move each task at most one level (shadow, suggestion, draft) "
                    "where the comparison supports it, never above the ceiling set by the three validating instances.",
                    "Mantener desactivada, repetir el modo sombra o subir cada tarea como máximo un nivel (sombra, "
                    "sugerencia, borrador) donde la comparación lo respalde, nunca por encima del techo que fijan las "
                    "tres instancias validadoras.",
                ),
                checkpoint="sponsor",
            ),
            step(
                8,
                "At any time, either signatory switches AI off alone; record the reason.",
                "En cualquier momento, cualquiera de los dos firmantes apaga la IA por sí solo; registrar el motivo.",
            ),
        ],
        "outputs": LL(
            [
                ("AI policy with its signatures and expiry", "Política de IA con sus firmas y su vencimiento"),
                ("Harness evaluation", "Evaluación del harness"),
                ("Comparison report with human control", "Informe de comparación con el control humano"),
            ]
        ),
        "time_limits": L(
            "Enabled periods of at most 90 days; switching off is immediate.",
            "Periodos habilitados de 90 días como máximo; el apagado es inmediato.",
        ),
        "controls": LL(
            [
                (
                    "Decisions attempted by AI: target 0 (recorded as violations)",
                    "Decisiones intentadas por la IA: meta 0 (registradas como infracciones)",
                ),
                ("Restricted data sent to a model: target 0", "Datos restringidos enviados a un modelo: meta 0"),
                (
                    "AI–human agreement in shadow mode (Table 8.1)",
                    "Concordancia IA–control humano en modo sombra (Tabla 8.1)",
                ),
            ]
        ),
        "running_case": L(
            "AI stays off in the running case. The software's demonstration compares shadow proposals with the human "
            "decisions on A, B and C using scripted answers; the figures are illustrative, not evidence.",
            "La IA permanece desactivada en el caso guía. La demostración del software compara propuestas en sombra con "
            "las decisiones humanas sobre A, B y C usando respuestas simuladas; las cifras son ilustrativas, no evidencia.",
        ),
    },
    {
        "id": "SOP-14",
        "version": "1.0",
        "phase": "governance",
        "sections": ["12.5"],
        "title": L(
            "AI learning cycle with the history",
            "Ciclo de aprendizaje de la IA con el histórico",
        ),
        "raci": {
            "R": ["governance_officer"],
            "A": ["sponsor"],
            "C": ["data_steward", "analyst", "reviewer"],
            "I": ["unit_owner"],
        },
        "purpose": L(
            "Use the accumulated history, even while AI is off, to improve the AI's proposals step by step, with a "
            "fixed hold-out set as the accompanying variable and the people involved able to understand and question "
            "what it learned.",
            "Usar el histórico acumulado, aun con la IA desactivada, para mejorar paso a paso las propuestas de la IA, "
            "con un conjunto de reserva fijo como variable de acompañamiento y con los involucrados en condiciones de "
            "entender y cuestionar lo aprendido.",
        ),
        "scope": L(
            "Organizations that keep a history of closed cases; it changes only the harness, never a band, a rule or "
            "the AI policy.",
            "Organizaciones que mantienen un histórico de casos cerrados; solo cambia el harness, nunca una banda, una "
            "regla ni la política de IA.",
        ),
        "trigger": L(
            "Every quarter or every 30 new closed cases; an objection recorded against a learning card.",
            "Cada trimestre o cada 30 casos cerrados nuevos; una objeción registrada a una tarjeta de aprendizaje.",
        ),
        "inputs": LL(
            [
                ("Closed and approved records (Section 9)", "Registros cerrados y aprobados (Sección 9)"),
                ("Approved harness in force", "Harness aprobado vigente"),
                ("Process metrics of earlier AI runs", "Métricas del proceso de las ejecuciones anteriores de la IA"),
            ]
        ),
        "steps": [
            step(
                1,
                "Prepare the learning data: closed and approved cases without restricted data, excluding those decided "
                "with AI in assisted mode; split off a fixed hold-out set that is never used for tuning.",
                "Preparar los datos de aprendizaje: casos cerrados y aprobados, sin datos restringidos y sin los "
                "decididos con la IA en modo asistido; separar un conjunto de reserva fijo que nunca se usa para ajustar.",
                checkpoint="data_steward",
            ),
            step(
                2,
                "Run the forced simulation of the harness in force on the development set: original cases, cases with "
                "missing data and cases with injected instructions; record the metrics.",
                "Ejecutar la simulación forzada del harness vigente sobre el conjunto de desarrollo: casos originales, "
                "con datos faltantes y con instrucciones inyectadas; registrar las métricas.",
            ),
            step(
                3,
                "Generate candidate versions with new parameters (examples from the history, grounding requirement, "
                "abstention when data is missing) and choose the best on the development set.",
                "Generar versiones candidatas con parámetros nuevos (ejemplos del histórico, exigencia de fundamento, "
                "abstención ante datos faltantes) y elegir la mejor en el conjunto de desarrollo.",
            ),
            step(
                4,
                "Evaluate the candidate and the version in force on the hold-out set.",
                "Evaluar la candidata y la versión vigente sobre el conjunto de reserva.",
                decision=(
                    "Propose the candidate only if no accompanying variable is worse and at least one is better.",
                    "Proponer la candidata solo si ninguna variable de acompañamiento empeora y al menos una mejora.",
                ),
            ),
            step(
                5,
                "Issue the learning card in plain language, present it to the people involved, and record and answer "
                "every objection.",
                "Emitir la tarjeta de aprendizaje en lenguaje sencillo, presentarla a los involucrados y registrar y "
                "responder cada objeción.",
            ),
            step(
                6,
                "Approve the new version; the approver is not its proposer and no objection is left unanswered.",
                "Aprobar la nueva versión; quien la aprueba no la propuso y no queda ninguna objeción sin respuesta.",
                checkpoint="sponsor",
            ),
            step(
                7,
                "If AI is off, use the new version only in the next shadow comparison (SOP-13); this procedure never "
                "enables AI.",
                "Si la IA está desactivada, usar la nueva versión solo en la próxima comparación en sombra (SOP-13); "
                "este procedimiento nunca habilita la IA.",
            ),
        ],
        "outputs": LL(
            [
                ("Learning data set with its digest", "Conjunto de aprendizaje con su huella"),
                ("Learning report and learning card", "Informe y tarjeta de aprendizaje"),
                ("Objections with their answers", "Objeciones con sus respuestas"),
                (
                    "Approved harness version, or the reason for not adopting it",
                    "Versión aprobada del harness, o el motivo para no adoptarla",
                ),
            ]
        ),
        "time_limits": L(
            "Full cycle within ten working days; objections answered within five working days.",
            "Ciclo completo en diez días hábiles; objeciones respondidas en cinco días hábiles.",
        ),
        "controls": LL(
            [
                ("Unsupported AI claims (Table 8.1)", "Afirmaciones sin respaldo de la IA (Tabla 8.1)"),
                ("Bias gap between groups (Table 12.11)", "Brecha de sesgo entre grupos (Tabla 12.11)"),
                (
                    "Restricted data in the learning set: target 0",
                    "Datos restringidos en el conjunto de aprendizaje: meta 0",
                ),
                ("Hold-out cases used for tuning: target 0", "Casos de reserva usados para ajustar: meta 0"),
            ]
        ),
        "running_case": L(
            "With three closed events there is no learning cycle. The software's demonstration uses a synthetic history "
            "of 30 cases and a simulated model; the figures are illustrative, not evidence.",
            "Con tres eventos cerrados no hay ciclo de aprendizaje. La demostración del software usa un histórico "
            "sintético de 30 casos y un modelo simulado; las cifras son ilustrativas, no evidencia.",
        ),
    },
    {
        "id": "SOP-15",
        "version": "1.0",
        "phase": "governance",
        "sections": ["12.6"],
        "title": L(
            "Contribution to shared learning repositories",
            "Contribución a repositorios compartidos de aprendizaje",
        ),
        "raci": {"R": ["governance_officer"], "A": ["sponsor"], "C": ["data_steward"], "I": ["unit_owner", "analyst"]},
        "purpose": L(
            "Pool histories between departments, organizations or with the software owner to improve the AI's "
            "learning, only under a data-use agreement that respects the data-protection law of the host country, "
            "and keep every decision about the organization's own AI on its own data.",
            "Reunir históricos entre departamentos, organizaciones o con el titular del software para mejorar el "
            "aprendizaje de la IA, solo bajo un acuerdo de uso de datos que respete la ley de protección de datos del "
            "país anfitrión, y mantener toda decisión sobre la IA propia sobre los datos propios.",
        ),
        "scope": L(
            "Institutional, consortium and software-owner repositories; restricted data never leaves the organization.",
            "Repositorios institucionales, de consorcio y del titular del software; los datos restringidos nunca "
            "salen de la organización.",
        ),
        "trigger": L(
            "A proposal to join a repository; a new common harness version; a change in the legal basis; the expiry "
            "of an agreement.",
            "Una propuesta de unirse a un repositorio; una nueva versión común del harness; un cambio en la base "
            "legal; el vencimiento de un acuerdo.",
        ),
        "inputs": LL(
            [
                ("Learning set of the organization (SOP-14)", "Conjunto de aprendizaje de la organización (SOP-14)"),
                (
                    "Draft data-use agreement and data licence",
                    "Borrador del acuerdo de uso de datos y de la licencia de datos",
                ),
                (
                    "Data-protection rules of the host country",
                    "Normas de protección de datos del país anfitrión",
                ),
            ]
        ),
        "steps": [
            step(
                1,
                "Choose the repository scope (institution, consortium or software owner) and the purposes; check the "
                "host country's data-protection law and any transfer rules.",
                "Elegir el nivel del repositorio (institución, consorcio o titular del software) y los propósitos; "
                "verificar la ley de protección de datos del país anfitrión y las reglas de transferencia.",
            ),
            step(
                2,
                "Sign the data-use agreement: purposes, licence, jurisdiction, residency region, transfer basis, expiry "
                "and right of withdrawal; the sponsor and the governance and security officer approve it.",
                "Firmar el acuerdo de uso de datos: propósitos, licencia, jurisdicción, región de residencia, base de "
                "transferencia, vencimiento y derecho de retiro; lo aprueban el patrocinador y el responsable de "
                "gobernanza y seguridad.",
                checkpoint="sponsor",
            ),
            step(
                3,
                "Prepare the contribution: development cases only (the hold-out set stays at home), pseudonymized; "
                "outside the institution, suppress groups with fewer than five cases and send free text only if it "
                "was reviewed and de-identified.",
                "Preparar la contribución: solo casos del conjunto de desarrollo (el de reserva se queda en la "
                "organización), con seudónimos; fuera de la institución, suprimir los grupos de menos de cinco casos y "
                "enviar texto libre solo si se revisó y desidentificó.",
                checkpoint="data_steward",
            ),
            step(
                4,
                "Record the contribution with its digest in the repository ledger and keep the statement.",
                "Registrar la contribución con su huella en el libro del repositorio y conservar el estado de cuenta.",
            ),
            step(
                5,
                "For each common harness version, evaluate it locally on the organization's hold-out set and return "
                "metrics only.",
                "Para cada versión común del harness, evaluarla localmente sobre el conjunto de reserva propio y "
                "devolver solo métricas.",
                decision=(
                    "Adopt the common version only if no participant is worse off and at least one is better.",
                    "Adoptar la versión común solo si ningún participante empeora y al menos uno mejora.",
                ),
            ),
            step(
                6,
                "Review the use of the contributed data with the ledger statement at least once a year.",
                "Revisar el uso de los datos aportados con el estado de cuenta del libro al menos una vez al año.",
            ),
            step(
                7,
                "Withdraw the contribution when the legal basis changes, the agreement expires or the organization "
                "decides so; the repository deletes the items and flags for re-evaluation every harness learned with "
                "them.",
                "Retirar la contribución cuando cambie la base legal, venza el acuerdo o la organización lo decida; el "
                "repositorio borra los elementos y marca para nueva evaluación todo harness aprendido con ellos.",
                checkpoint="sponsor",
            ),
        ],
        "outputs": LL(
            [
                ("Signed data-use agreement and data licence", "Acuerdo de uso de datos y licencia de datos firmados"),
                ("Ledger statement of contributions", "Estado de cuenta de las contribuciones"),
                ("Federated evaluation results", "Resultados de la evaluación federada"),
            ]
        ),
        "time_limits": L(
            "Agreements reviewed at least once a year; withdrawal executed within 30 days.",
            "Acuerdos revisados al menos una vez al año; retiro ejecutado en 30 días.",
        ),
        "controls": LL(
            [
                ("Restricted data in a repository: target 0", "Datos restringidos en un repositorio: meta 0"),
                ("Hold-out cases sent to a repository: target 0", "Casos de reserva enviados a un repositorio: meta 0"),
                (
                    "Participants worse off after adopting a common version: target 0",
                    "Participantes que empeoran tras adoptar una versión común: meta 0",
                ),
            ]
        ),
        "running_case": L(
            "The running case has one organization and no repository. The software's demonstration pools two "
            "synthetic organizations in a consortium repository and evaluates the common candidate on each one's "
            "hold-out set; the figures are illustrative, not evidence.",
            "El caso guía tiene una sola organización y ningún repositorio. La demostración del software reúne dos "
            "organizaciones sintéticas en un repositorio de consorcio y evalúa la candidata común sobre el conjunto de "
            "reserva de cada una; las cifras son ilustrativas, no evidencia.",
        ),
    },
]

PACK = {
    "pack_id": "seamwise-sop-1.2",
    "framework_version": "1.7",
    "pack_version": "1.7",
    "status": L("Pilot — not yet validated in operation", "Piloto — aún no validado en operación"),
    "owner": "Jorge R. Mendoza A.",
    "review_cycle": L("Annually, and after the pilot of SOP-12", "Anual, y después del piloto del SOP-12"),
    "standard_basis": L(
        "ISO 9001:2015, clause 7.5 (documented information)", "ISO 9001:2015, apartado 7.5 (información documentada)"
    ),
    "roles": ROLES,
    "sops": SOPS,
}

OUT = Path(__file__).resolve().parents[1] / "src" / "seamwise" / "sops" / "sop-pack-1.2.json"


def _typeset(node, lang=""):
    """Typographic apostrophes in English text (’), the same as in the framework document."""
    if isinstance(node, dict):
        return {k: _typeset(v, k if k in ("en", "es") else lang) for k, v in node.items()}
    if isinstance(node, list):
        return [_typeset(v, lang) for v in node]
    if isinstance(node, str) and lang == "en":
        return re.sub(r"(?<=[A-Za-z])'(?=[A-Za-z])", "’", node)
    return node


def build() -> str:
    return json.dumps(_typeset(PACK), ensure_ascii=False, indent=1) + "\n"


if __name__ == "__main__":
    OUT.write_text(build(), encoding="utf-8")
    print(f"wrote {OUT} ({len(SOPS)} SOPs)")
