"""Herramienta para actualizar Google Sheets con gastos e ingresos."""
import os
import io
import json
import base64
from datetime import datetime, timedelta
from typing import Literal, Optional
from collections import defaultdict
import gspread
from google.oauth2.service_account import Credentials

# Importar matplotlib para gráficos
try:
    import matplotlib
    matplotlib.use('Agg')  # Backend sin GUI
    import matplotlib.pyplot as plt
    MATPLOTLIB_AVAILABLE = True
except ImportError:
    MATPLOTLIB_AVAILABLE = False


# Configuración del spreadsheet
SPREADSHEET_ID = os.environ.get(
    "GOOGLE_SPREADSHEET_ID",
)

# Scopes necesarios para Google Sheets
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive"
]


def _get_sheets_client() -> gspread.Client:
    """Obtiene el cliente de Google Sheets autenticado."""
    # Intentar cargar credenciales desde variable de entorno
    creds_json = os.environ.get("GOOGLE_CREDENTIALS_JSON")
    
    if creds_json:
        # Credenciales desde variable de entorno (JSON string)
        creds_dict = json.loads(creds_json)
        credentials = Credentials.from_service_account_info(creds_dict, scopes=SCOPES)
    else:
        # Credenciales desde archivo
        creds_path = os.environ.get(
            "GOOGLE_APPLICATION_CREDENTIALS",
            "credentials.json"
        )
        credentials = Credentials.from_service_account_file(creds_path, scopes=SCOPES)
    
    return gspread.authorize(credentials)


def add_expense_or_income(
    fecha: str,
    tipo: Literal["Gasto", "Ingreso"],
    importe: float,
    sector: str,
    descripcion: str = ""
) -> str:
    """
    Añade un gasto o ingreso al Google Sheet.
    
    Args:
        fecha: Fecha de la transacción en formato YYYY-MM-DD (ej: 2026-01-24)
        tipo: Tipo de transacción, debe ser "Gasto" o "Ingreso"
        importe: Cantidad en euros (número positivo)
        sector: Categoría del gasto/ingreso (ej: Gimnasio, Comida, Transporte, Nómina, Freelance)
        descripcion: Descripción opcional de la transacción
        
    Returns:
        Mensaje de confirmación con los datos añadidos
    """
    try:
        # Validar fecha
        try:
            fecha_parsed = datetime.strptime(fecha, "%Y-%m-%d")
            fecha_formateada = fecha_parsed.strftime("%d/%m/%Y")
        except ValueError:
            return f"Error: La fecha '{fecha}' no tiene el formato correcto. Usa YYYY-MM-DD (ej: 2026-01-24)"
        
        # Validar importe
        if importe <= 0:
            return f"Error: El importe debe ser un número positivo. Recibido: {importe}"
        
        # Validar tipo
        if tipo not in ["Gasto", "Ingreso"]:
            return f"Error: El tipo debe ser 'Gasto' o 'Ingreso'. Recibido: {tipo}"
        
        # Conectar a Google Sheets
        client = _get_sheets_client()
        spreadsheet = client.open_by_key(SPREADSHEET_ID)
        worksheet = spreadsheet.sheet1  # Primera hoja
        
        # Preparar la fila
        nueva_fila = [
            fecha_formateada,
            tipo,
            f"{importe:.2f}",
            sector.capitalize(),
            descripcion
        ]
        
        # Añadir la fila al final
        worksheet.append_row(nueva_fila, value_input_option="USER_ENTERED")
        
        # Mensaje de confirmación
        emoji = "💸" if tipo == "Gasto" else "💰"
        return (
            f"{emoji} ¡Registrado correctamente!\n\n"
            f"📅 Fecha: {fecha_formateada}\n"
            f"📊 Tipo: {tipo}\n"
            f"💶 Importe: {importe:.2f}€\n"
            f"🏷️ Sector: {sector.capitalize()}\n"
            f"📝 Descripción: {descripcion or 'Sin descripción'}"
        )
        
    except gspread.exceptions.SpreadsheetNotFound:
        return (
            f"Error: No se encontró el spreadsheet con ID '{SPREADSHEET_ID}'. "
            "Verifica que el ID sea correcto y que hayas compartido el documento "
            "con el email de la cuenta de servicio."
        )
    except gspread.exceptions.APIError as e:
        return f"Error de API de Google Sheets: {str(e)}"
    except Exception as e:
        return f"Error inesperado al añadir el registro: {str(e)}"


def get_recent_transactions(num_rows: int = 5) -> str:
    """
    Obtiene las últimas transacciones del Google Sheet.
    
    Args:
        num_rows: Número de transacciones recientes a mostrar (máximo 20)
        
    Returns:
        Resumen de las últimas transacciones
    """
    try:
        num_rows = min(num_rows, 20)  # Limitar a 20 máximo
        
        client = _get_sheets_client()
        spreadsheet = client.open_by_key(SPREADSHEET_ID)
        worksheet = spreadsheet.sheet1
        
        # Obtener todas las filas
        all_rows = worksheet.get_all_values()
        
        if len(all_rows) <= 1:  # Solo cabecera o vacío
            return "📋 No hay transacciones registradas todavía."
        
        # Obtener las últimas filas (excluyendo cabecera)
        recent = all_rows[-num_rows:] if len(all_rows) > num_rows else all_rows[1:]
        
        # Formatear respuesta
        result = f"📋 Últimas {len(recent)} transacciones:\n\n"
        
        for row in reversed(recent):  # Mostrar de más reciente a más antiguo
            if len(row) >= 4:
                fecha = row[0]
                tipo = row[1]
                importe = row[2]
                sector = row[3]
                descripcion = row[4] if len(row) > 4 else ""
                
                emoji = "💸" if tipo == "Gasto" else "💰"
                result += f"{emoji} {fecha} | {tipo} | {importe}€ | {sector}"
                if descripcion:
                    result += f" | {descripcion}"
                result += "\n"
        
        return result
        
    except Exception as e:
        return f"Error al obtener las transacciones: {str(e)}"


def _get_all_transactions() -> list[dict]:
    """Obtiene todas las transacciones como lista de diccionarios."""
    client = _get_sheets_client()
    spreadsheet = client.open_by_key(SPREADSHEET_ID)
    worksheet = spreadsheet.sheet1
    
    all_rows = worksheet.get_all_values()
    
    if len(all_rows) <= 1:
        return []
    
    transactions = []
    for row in all_rows[1:]:  # Saltar cabecera
        if len(row) >= 4:
            try:
                # Parsear fecha (formato DD/MM/YYYY)
                fecha_str = row[0]
                try:
                    fecha = datetime.strptime(fecha_str, "%d/%m/%Y")
                except ValueError:
                    fecha = datetime.strptime(fecha_str, "%Y-%m-%d")
                
                # Parsear importe
                importe_str = row[2].replace(",", ".").replace("€", "").strip()
                importe = float(importe_str)
                
                transactions.append({
                    "fecha": fecha,
                    "tipo": row[1],
                    "importe": importe,
                    "sector": row[3],
                    "descripcion": row[4] if len(row) > 4 else ""
                })
            except (ValueError, IndexError):
                continue
    
    return transactions


def get_financial_summary(
    periodo: Literal["semana", "mes", "año", "todo"] = "mes"
) -> str:
    """
    Obtiene un resumen financiero del periodo especificado.
    
    Args:
        periodo: Periodo a analizar - "semana", "mes", "año" o "todo"
        
    Returns:
        Resumen con totales de ingresos, gastos, balance y desglose por sector
    """
    try:
        transactions = _get_all_transactions()
        
        if not transactions:
            return "📊 No hay transacciones registradas todavía."
        
        # Filtrar por periodo
        ahora = datetime.now()
        if periodo == "semana":
            inicio = ahora - timedelta(days=7)
            periodo_texto = "última semana"
        elif periodo == "mes":
            inicio = ahora - timedelta(days=30)
            periodo_texto = "último mes"
        elif periodo == "año":
            inicio = ahora - timedelta(days=365)
            periodo_texto = "último año"
        else:
            inicio = datetime.min
            periodo_texto = "todo el histórico"
        
        filtered = [t for t in transactions if t["fecha"] >= inicio]
        
        if not filtered:
            return f"📊 No hay transacciones en {periodo_texto}."
        
        # Calcular totales
        total_ingresos = sum(t["importe"] for t in filtered if t["tipo"] == "Ingreso")
        total_gastos = sum(t["importe"] for t in filtered if t["tipo"] == "Gasto")
        balance = total_ingresos - total_gastos
        
        # Desglose por sector (solo gastos)
        gastos_por_sector = defaultdict(float)
        for t in filtered:
            if t["tipo"] == "Gasto":
                gastos_por_sector[t["sector"]] += t["importe"]
        
        # Ordenar sectores por importe
        sectores_ordenados = sorted(gastos_por_sector.items(), key=lambda x: x[1], reverse=True)
        
        # Formatear respuesta
        balance_emoji = "📈" if balance >= 0 else "📉"
        result = f"""📊 **Resumen financiero ({periodo_texto})**

💰 **Ingresos totales:** {total_ingresos:.2f}€
💸 **Gastos totales:** {total_gastos:.2f}€
{balance_emoji} **Balance:** {balance:+.2f}€

📂 **Gastos por sector:**
"""
        
        for sector, importe in sectores_ordenados:
            porcentaje = (importe / total_gastos * 100) if total_gastos > 0 else 0
            result += f"  • {sector}: {importe:.2f}€ ({porcentaje:.1f}%)\n"
        
        result += f"\n📝 Total de movimientos: {len(filtered)}"
        
        return result
        
    except Exception as e:
        return f"Error al generar el resumen: {str(e)}"


def search_transactions(
    sector: Optional[str] = None,
    tipo: Optional[Literal["Gasto", "Ingreso"]] = None,
    fecha_desde: Optional[str] = None,
    fecha_hasta: Optional[str] = None,
    descripcion: Optional[str] = None,
    limite: int = 10
) -> str:
    """
    Busca transacciones con filtros opcionales.
    
    Args:
        sector: Filtrar por sector/categoría (ej: "Alimentación", "Transporte")
        tipo: Filtrar por tipo ("Gasto" o "Ingreso")
        fecha_desde: Fecha inicio en formato YYYY-MM-DD
        fecha_hasta: Fecha fin en formato YYYY-MM-DD
        descripcion: Buscar texto en la descripción
        limite: Número máximo de resultados (máximo 50)
        
    Returns:
        Lista de transacciones que coinciden con los filtros
    """
    try:
        transactions = _get_all_transactions()
        
        if not transactions:
            return "📋 No hay transacciones registradas."
        
        limite = min(limite, 50)
        filtered = transactions.copy()
        
        # Aplicar filtros
        if sector:
            filtered = [t for t in filtered if t["sector"].lower() == sector.lower()]
        
        if tipo:
            filtered = [t for t in filtered if t["tipo"] == tipo]
        
        if fecha_desde:
            try:
                desde = datetime.strptime(fecha_desde, "%Y-%m-%d")
                filtered = [t for t in filtered if t["fecha"] >= desde]
            except ValueError:
                pass
        
        if fecha_hasta:
            try:
                hasta = datetime.strptime(fecha_hasta, "%Y-%m-%d")
                filtered = [t for t in filtered if t["fecha"] <= hasta]
            except ValueError:
                pass
        
        if descripcion:
            filtered = [t for t in filtered 
                       if descripcion.lower() in t["descripcion"].lower()]
        
        if not filtered:
            return "🔍 No se encontraron transacciones con esos filtros."
        
        # Ordenar por fecha (más reciente primero) y limitar
        filtered = sorted(filtered, key=lambda x: x["fecha"], reverse=True)[:limite]
        
        # Calcular total
        total = sum(t["importe"] for t in filtered)
        
        # Formatear respuesta
        filtros_activos = []
        if sector: filtros_activos.append(f"sector={sector}")
        if tipo: filtros_activos.append(f"tipo={tipo}")
        if fecha_desde: filtros_activos.append(f"desde={fecha_desde}")
        if fecha_hasta: filtros_activos.append(f"hasta={fecha_hasta}")
        if descripcion: filtros_activos.append(f"descripción contiene '{descripcion}'")
        
        filtros_str = ", ".join(filtros_activos) if filtros_activos else "ninguno"
        
        result = f"🔍 **Búsqueda de transacciones**\n"
        result += f"Filtros: {filtros_str}\n"
        result += f"Resultados: {len(filtered)} (mostrando máx. {limite})\n\n"
        
        for t in filtered:
            emoji = "💸" if t["tipo"] == "Gasto" else "💰"
            fecha_str = t["fecha"].strftime("%d/%m/%Y")
            result += f"{emoji} {fecha_str} | {t['importe']:.2f}€ | {t['sector']}"
            if t["descripcion"]:
                result += f" | {t['descripcion']}"
            result += "\n"
        
        result += f"\n💶 **Total:** {total:.2f}€"
        
        return result
        
    except Exception as e:
        return f"Error en la búsqueda: {str(e)}"


async def generate_expense_chart(
    tool_context,
    tipo_grafico: Literal["sectores", "temporal", "comparativa"] = "sectores",
    periodo: Literal["semana", "mes", "año", "todo"] = "mes"
) -> str:
    """
    Genera un gráfico de los gastos/ingresos y lo muestra en el chat.
    
    Args:
        tool_context: Contexto de la herramienta ADK (se pasa automáticamente)
        tipo_grafico: Tipo de gráfico a generar:
            - "sectores": Gráfico de tarta con distribución por categoría
            - "temporal": Gráfico de líneas con evolución temporal
            - "comparativa": Gráfico de barras comparando ingresos vs gastos
        periodo: Periodo a analizar - "semana", "mes", "año" o "todo"
        
    Returns:
        Mensaje con la descripción del gráfico generado
    """
    # Importar types para crear el artifact
    from google.genai import types
    
    if not MATPLOTLIB_AVAILABLE:
        return "❌ Error: matplotlib no está instalado. Ejecuta: pip install matplotlib"
    
    try:
        transactions = _get_all_transactions()
        
        if not transactions:
            return "❌ No hay transacciones para generar el gráfico."
        
        # Filtrar por periodo
        ahora = datetime.now()
        if periodo == "semana":
            inicio = ahora - timedelta(days=7)
            periodo_texto = "última semana"
        elif periodo == "mes":
            inicio = ahora - timedelta(days=30)
            periodo_texto = "último mes"
        elif periodo == "año":
            inicio = ahora - timedelta(days=365)
            periodo_texto = "último año"
        else:
            inicio = datetime.min
            periodo_texto = "todo el histórico"
        
        filtered = [t for t in transactions if t["fecha"] >= inicio]
        
        if not filtered:
            return f"❌ No hay transacciones en {periodo_texto}."
        
        # Configurar estilo
        plt.style.use('seaborn-v0_8-whitegrid')
        fig, ax = plt.subplots(figsize=(10, 6))
        
        resumen_datos = ""
        
        if tipo_grafico == "sectores":
            # Gráfico de tarta por sectores (solo gastos)
            gastos_por_sector = defaultdict(float)
            for t in filtered:
                if t["tipo"] == "Gasto":
                    gastos_por_sector[t["sector"]] += t["importe"]
            
            if not gastos_por_sector:
                plt.close()
                return "❌ No hay gastos en este periodo para el gráfico de sectores."
            
            sectores = list(gastos_por_sector.keys())
            valores = list(gastos_por_sector.values())
            total_gastos = sum(valores)
            
            colors = plt.cm.Set3(range(len(sectores)))
            wedges, texts, autotexts = ax.pie(
                valores, labels=sectores, autopct='%1.1f%%',
                colors=colors, startangle=90
            )
            ax.set_title(f'Distribución de gastos por sector ({periodo_texto})')
            
            # Crear resumen de datos
            resumen_datos = f"\n\n📊 **Desglose por sector:**\n"
            for sector, valor in sorted(zip(sectores, valores), key=lambda x: x[1], reverse=True):
                pct = (valor / total_gastos * 100)
                resumen_datos += f"  • {sector}: {valor:.2f}€ ({pct:.1f}%)\n"
            resumen_datos += f"\n💶 **Total gastos:** {total_gastos:.2f}€"
            
            descripcion = f"📈 Gráfico de tarta: distribución de gastos por sector ({periodo_texto})."
            filename = f"grafico_sectores_{periodo}.png"
            
        elif tipo_grafico == "temporal":
            # Gráfico de líneas temporal
            gastos_por_dia = defaultdict(float)
            ingresos_por_dia = defaultdict(float)
            
            for t in filtered:
                dia = t["fecha"].strftime("%Y-%m-%d")
                if t["tipo"] == "Gasto":
                    gastos_por_dia[dia] += t["importe"]
                else:
                    ingresos_por_dia[dia] += t["importe"]
            
            # Ordenar por fecha
            todas_fechas = sorted(set(gastos_por_dia.keys()) | set(ingresos_por_dia.keys()))
            gastos = [gastos_por_dia.get(f, 0) for f in todas_fechas]
            ingresos = [ingresos_por_dia.get(f, 0) for f in todas_fechas]
            
            # Formatear fechas para el eje X
            fechas_display = [datetime.strptime(f, "%Y-%m-%d").strftime("%d/%m") for f in todas_fechas]
            
            ax.plot(fechas_display, gastos, 'r-o', label='Gastos', linewidth=2, markersize=6)
            ax.plot(fechas_display, ingresos, 'g-o', label='Ingresos', linewidth=2, markersize=6)
            ax.set_xlabel('Fecha')
            ax.set_ylabel('Euros (€)')
            ax.set_title(f'Evolución de ingresos y gastos ({periodo_texto})')
            ax.legend()
            plt.xticks(rotation=45, ha='right')
            
            total_gastos = sum(gastos)
            total_ingresos = sum(ingresos)
            resumen_datos = f"\n\n📊 **Resumen del periodo:**\n"
            resumen_datos += f"  • Total ingresos: {total_ingresos:.2f}€\n"
            resumen_datos += f"  • Total gastos: {total_gastos:.2f}€\n"
            resumen_datos += f"  • Balance: {total_ingresos - total_gastos:+.2f}€\n"
            resumen_datos += f"  • Días con movimientos: {len(todas_fechas)}"
            
            descripcion = f"📈 Gráfico temporal: evolución de ingresos y gastos ({periodo_texto})."
            filename = f"grafico_temporal_{periodo}.png"
            
        elif tipo_grafico == "comparativa":
            # Gráfico de barras comparativo
            total_ingresos = sum(t["importe"] for t in filtered if t["tipo"] == "Ingreso")
            total_gastos = sum(t["importe"] for t in filtered if t["tipo"] == "Gasto")
            balance = total_ingresos - total_gastos
            
            categorias = ['Ingresos', 'Gastos', 'Balance']
            valores = [total_ingresos, total_gastos, balance]
            colores = ['green', 'red', 'blue' if balance >= 0 else 'orange']
            
            bars = ax.bar(categorias, valores, color=colores)
            ax.set_ylabel('Euros (€)')
            ax.set_title(f'Comparativa financiera ({periodo_texto})')
            
            # Añadir valores sobre las barras
            for bar, valor in zip(bars, valores):
                height = bar.get_height()
                ax.annotate(f'{valor:.2f}€',
                           xy=(bar.get_x() + bar.get_width() / 2, height),
                           xytext=(0, 3),
                           textcoords="offset points",
                           ha='center', va='bottom', fontsize=12, fontweight='bold')
            
            balance_emoji = "📈" if balance >= 0 else "📉"
            resumen_datos = f"\n\n📊 **Resumen financiero:**\n"
            resumen_datos += f"  💰 Ingresos: {total_ingresos:.2f}€\n"
            resumen_datos += f"  💸 Gastos: {total_gastos:.2f}€\n"
            resumen_datos += f"  {balance_emoji} Balance: {balance:+.2f}€"
            
            descripcion = f"📈 Gráfico comparativo: ingresos vs gastos ({periodo_texto})."
            filename = f"grafico_comparativa_{periodo}.png"
        
        plt.tight_layout()
        
        # Guardar imagen en buffer
        buffer = io.BytesIO()
        plt.savefig(buffer, format='png', dpi=150, bbox_inches='tight')
        buffer.seek(0)
        image_bytes = buffer.getvalue()
        plt.close()
        
        # Crear artifact y guardarlo usando tool_context
        image_artifact = types.Part.from_bytes(
            data=image_bytes,
            mime_type="image/png"
        )
        
        # Guardar como artifact para que se muestre en el chat
        version = await tool_context.save_artifact(filename=filename, artifact=image_artifact)
        
        return f"""✅ ¡Gráfico generado!

{descripcion}
{resumen_datos}"""
        
    except Exception as e:
        try:
            plt.close()
        except:
            pass
        return f"❌ Error al generar el gráfico: {str(e)}"
