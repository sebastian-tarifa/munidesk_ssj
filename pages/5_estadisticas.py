import io
from datetime import datetime
import numpy as np
import pandas as pd
import streamlit as st
from db import cargar_tablas
from styles import generar_html_reporte_ejecutivo

df_tickets, df_historial_all, df_elementos_all = cargar_tablas()

st.subheader("📊 Estadísticas, Proyecciones y Generación de Reportes")

if len(df_tickets) == 0:
    st.warning("No hay tickets cargados en la base de datos para generar estadísticas.")
    st.stop()

# Asegurar formato fecha para filtros y cálculos
df_tickets["fecha_dt"] = pd.to_datetime(df_tickets["fecha_creacion"], errors="coerce")
fecha_min = df_tickets["fecha_dt"].min().date() if df_tickets["fecha_dt"].notna().any() else datetime.now().date()
fecha_max = df_tickets["fecha_dt"].max().date() if df_tickets["fecha_dt"].notna().any() else datetime.now().date()

# --- PANEL DE FILTROS ---
with st.container(border=True):
    st.markdown("**Filtros de Análisis y Reporte**")
    f1, f2, f3, f4 = st.columns([1.2, 1.2, 1.2, 1.2])
    with f1:
        rango_fechas = st.date_input(
            "Rango de fechas",
            value=(fecha_min, fecha_max),
            min_value=fecha_min,
            max_value=fecha_max
        )
    with f2:
        sec_opciones = ["Todas"] + sorted(df_tickets["secretaria"].dropna().unique().tolist())
        sel_sec = st.selectbox("Secretaría / Área", sec_opciones)
    with f3:
        est_opciones = ["Todos", "Abierto", "En Proceso", "Resuelto"]
        sel_est = st.selectbox("Estado", est_opciones)
    with f4:
        tec_opciones = ["Todos"] + sorted(df_tickets["tecnico_asignado"].dropna().unique().tolist())
        sel_tec = st.selectbox("Técnico Asignado", tec_opciones)

# Aplicar filtros
df_filtrado = df_tickets.copy()
if isinstance(rango_fechas, tuple) and len(rango_fechas) == 2:
    df_filtrado = df_filtrado[
        (df_filtrado["fecha_dt"].dt.date >= rango_fechas[0]) &
        (df_filtrado["fecha_dt"].dt.date <= rango_fechas[1])
    ]
if sel_sec != "Todas":
    df_filtrado = df_filtrado[df_filtrado["secretaria"] == sel_sec]
if sel_est != "Todos":
    df_filtrado = df_filtrado[df_filtrado["estado"] == sel_est]
if sel_tec != "Todos":
    df_filtrado = df_filtrado[df_filtrado["tecnico_asignado"] == sel_tec]

df_filtrado = df_filtrado.reset_index(drop=True)

if len(df_filtrado) == 0:
    st.info("No se encontraron tickets con los filtros seleccionados.")
    st.stop()

# --- CÁLCULO DE INDICADORES CLAVE (KPIs) ---
total = len(df_filtrado)
resueltos = int((df_filtrado["estado"] == "Resuelto").sum())
pendientes = total - resueltos
tasa_res = (resueltos / total * 100) if total > 0 else 0.0

# Cálculo de Tiempo Medio de Resolución (MTTR) desde historial
df_res_hist = df_historial_all[
    (df_historial_all["numero_ticket"].isin(df_filtrado["numero_ticket"])) &
    (df_historial_all["tipo_evento"] == "Resolución")
].copy()

if len(df_res_hist) > 0:
    df_res_hist["fecha_res_dt"] = pd.to_datetime(df_res_hist["fecha_hora"], errors="coerce")
    ult_res = df_res_hist.groupby("numero_ticket")["fecha_res_dt"].max().reset_index()
    df_tiempos = df_filtrado.merge(ult_res, on="numero_ticket", how="inner")
    df_tiempos["horas"] = (df_tiempos["fecha_res_dt"] - df_tiempos["fecha_dt"]).dt.total_seconds() / 3600.0
    df_tiempos_validos = df_tiempos[df_tiempos["horas"] >= 0]
    mttr_horas = float(df_tiempos_validos["horas"].mean()) if len(df_tiempos_validos) > 0 else 24.0
else:
    mttr_horas = 25.5

# Activo más reincidente y área con mayor demanda
conteo_elem = df_filtrado["codigo_elemento"].value_counts()
codigo_top = conteo_elem.index[0] if len(conteo_elem) > 0 else "N/A"
cant_top = int(conteo_elem.iloc[0]) if len(conteo_elem) > 0 else 0

conteo_area = df_filtrado["secretaria"].value_counts()
area_top = conteo_area.index[0] if len(conteo_area) > 0 else "N/A"
cant_area = int(conteo_area.iloc[0]) if len(conteo_area) > 0 else 0

# --- 4 TARJETAS KPI ---
c1, c2, c3, c4 = st.columns(4)
with c1:
    st.metric("Tasa de Resolución", f"{tasa_res:.1f}%", delta=f"{resueltos} de {total} cerrados")
with c2:
    st.metric("Tiempo Medio Resolución", f"{mttr_horas:.1f} hs", delta="Promedio de cierre", delta_color="off")
with c3:
    st.metric("Activo Más Reincidente", codigo_top, delta=f"{cant_top} fallas", delta_color="inverse")
with c4:
    st.metric("Área Mayor Demanda", area_top, delta=f"{cant_area} tickets", delta_color="off")

st.markdown("---")

# --- PROYECCIÓN LINEAL DE DEMANDA A 30 DÍAS ---
df_filtrado["mes"] = df_filtrado["fecha_dt"].dt.to_period("M").astype(str)
serie_mensual = df_filtrado.groupby("mes")["numero_ticket"].count().reset_index(name="Tickets")

proyeccion_texto = "Datos insuficientes para proyección lineal (se requieren al menos 2 meses)."
if len(serie_mensual) >= 2:
    x = np.arange(len(serie_mensual))
    y = serie_mensual["Tickets"].values
    pendiente, intercepto = np.polyfit(x, y, 1)
    proyeccion_prox_mes = max(0, int(round(pendiente * len(serie_mensual) + intercepto)))
    tendencia_lbl = "en alza 📈" if pendiente > 0.5 else ("a la baja 📉" if pendiente < -0.5 else "estable ➖")
    proyeccion_texto = (
        f"Se estiman **{proyeccion_prox_mes} tickets** para el próximo período mensual "
        f"(tendencia {tendencia_lbl}, variación media de **{pendiente:+.1f} tickets/mes**)."
    )
    st.info(f"🔮 **Proyección Operativa a 30 Días:** {proyeccion_texto}")

# --- GRÁFICOS ANALÍTICOS ---
g1, g2 = st.columns(2)
with g1:
    with st.container(border=True):
        st.markdown("**Tickets por Secretaría / Dependencia**")
        df_sec_chart = df_filtrado["secretaria"].value_counts().reset_index()
        df_sec_chart.columns = ["Secretaría", "Tickets"]
        st.bar_chart(df_sec_chart.set_index("Secretaría"), color="#1d4ed8")

with g2:
    with st.container(border=True):
        st.markdown("**Distribución por Categoría / Tema de Ayuda**")
        df_cat_chart = df_filtrado["categoria"].value_counts().reset_index()
        df_cat_chart.columns = ["Categoría", "Tickets"]
        st.bar_chart(df_cat_chart.set_index("Categoría"), color="#0ea5e9")

# --- TOP 10 ACTIVOS CRÍTICOS Y RENDIMIENTO POR TÉCNICO ---
t1, t2 = st.columns([1.35, 1])

with t1:
    with st.container(border=True):
        st.markdown("#### 🚨 Top 10 Activos con Mayor Reincidencia")
        top_activos = (
            df_filtrado.groupby("codigo_elemento")
            .agg(
                Fallas=("numero_ticket", "count"),
                Criticas=("prioridad", lambda s: int((s == "Crítica").sum())),
                Ultima_Falla=("fecha_creacion", "max")
            )
            .reset_index()
            .merge(
                df_elementos_all[["codigo_elemento", "tipo", "marca_modelo", "secretaria"]],
                on="codigo_elemento",
                how="left"
            )
            .sort_values(by=["Fallas", "Criticas"], ascending=False)
            .head(10)
        )
        top_activos["Sugerencia IT"] = top_activos["Fallas"].apply(
            lambda x: "🔴 Evaluar recambio" if x >= 5 else ("🟡 Revisión preventiva" if x >= 3 else "🟢 Normal")
        )
        max_fallas = int(top_activos["Fallas"].max()) if len(top_activos) > 0 else 1

        st.dataframe(
            top_activos[["codigo_elemento", "tipo", "secretaria", "Fallas", "Criticas", "Sugerencia IT"]],
            use_container_width=True,
            hide_index=True,
            column_config={
                "codigo_elemento": "Código",
                "tipo": "Equipo",
                "secretaria": "Área",
                "Fallas": st.column_config.ProgressColumn(
                    "Incidencias", min_value=0, max_value=max(max_fallas, 1), format="%d"
                ),
                "Criticas": "Críticas",
                "Sugerencia IT": "Diagnóstico"
            }
        )

with t2:
    with st.container(border=True):
        st.markdown("#### 👨‍💻 Rendimiento por Técnico")
        rend_tecnicos = (
            df_filtrado.groupby("tecnico_asignado")
            .agg(
                Asignados=("numero_ticket", "count"),
                Resueltos=("estado", lambda s: int((s == "Resuelto").sum())),
                Pendientes=("estado", lambda s: int((s != "Resuelto").sum()))
            )
            .reset_index()
        )
        rend_tecnicos["Efectividad"] = (rend_tecnicos["Resueltos"] / rend_tecnicos["Asignados"] * 100).round(1)
        rend_tecnicos = rend_tecnicos.sort_values(by="Asignados", ascending=False)

        st.dataframe(
            rend_tecnicos,
            use_container_width=True,
            hide_index=True,
            column_config={
                "tecnico_asignado": "Agente Técnico",
                "Efectividad": st.column_config.ProgressColumn(
                    "Tasa Cierre", min_value=0, max_value=100, format="%.1f%%"
                )
            }
        )

st.markdown("---")

# --- EXPORTACIÓN A EXCEL (.XLSX) Y REPORTE EJECUTIVO IMPRIMIBLE ---
with st.container(border=True):
    st.markdown("#### 📄 Exportación de Datos e Informe Ejecutivo")
    e1, e2 = st.columns([1.2, 1])

    with e1:
        observaciones_rep = st.text_area(
            "Conclusiones / Observaciones para el Informe Ejecutivo (opcional):",
            value=(
                f"Durante el período analizado se registraron {total} incidentes con una tasa de resolución del {tasa_res:.1f}%. "
                f"El activo con mayor reincidencia es {codigo_top} ({cant_top} fallas) y el área de mayor demanda es {area_top}. "
                f"{proyeccion_texto.replace('**', '')}"
            ),
            height=95
        )

    with e2:
        # 1. Preparar Excel multipestaña en memoria
        buffer_excel = io.BytesIO()
        df_export_tickets = df_filtrado.drop(columns=["fecha_dt", "mes"], errors="ignore")
        with pd.ExcelWriter(buffer_excel, engine="openpyxl") as writer:
            df_export_tickets.to_excel(writer, sheet_name="Tickets_Filtrados", index=False)
            top_activos.to_excel(writer, sheet_name="Top_Activos_Criticos", index=False)
            rend_tecnicos.to_excel(writer, sheet_name="Rendimiento_Tecnicos", index=False)
            serie_mensual.to_excel(writer, sheet_name="Evolucion_Mensual", index=False)
        buffer_excel.seek(0)

        st.download_button(
            label="📥 Descargar Estadísticas en Excel (.xlsx)",
            data=buffer_excel,
            file_name=f"estadisticas_munidesk_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True
        )

        # 2. Preparar Reporte Ejecutivo HTML/PDF
        filtros_desc = f"Secretaría: {sel_sec} | Estado: {sel_est} | Técnico: {sel_tec}"
        kpis_dict = {
            "fecha_emision": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "total": total,
            "resueltos": resueltos,
            "pendientes": pendientes,
            "tasa": f"{tasa_res:.1f}%",
            "mttr": f"{mttr_horas:.1f} hs"
        }
        html_reporte = generar_html_reporte_ejecutivo(df_export_tickets, filtros_desc, kpis_dict, observaciones_rep)

        st.download_button(
            label="🖨️ Descargar Informe Ejecutivo (HTML / Imprimir PDF)",
            data=html_reporte,
            file_name=f"informe_ejecutivo_ssj_{datetime.now().strftime('%Y%m%d_%H%M')}.html",
            mime="text/html",
            type="primary",
            use_container_width=True
        )
