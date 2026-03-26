import subprocess
import sys

# ─── Instalación de dependencias ──────────────────────────────────────────────

subprocess.check_call([sys.executable, "-m", "pip", "install", "requests", "deep-translator"])

# ─────────────────────────────────────────────────────────────────────────────

import requests
import threading
import tkinter as tk
from tkinter import ttk, scrolledtext
from deep_translator import GoogleTranslator

# ─── Configuración ────────────────────────────────────────────────────────────

FDA_BASE_URL = "https://api.fda.gov/drug/label.json"
MAX_CHARS    = 4999

# ─── Utilidades ───────────────────────────────────────────────────────────────

def traducir(texto: str, source: str = "en", target: str = "es") -> str:
    try:
        return GoogleTranslator(source=source, target=target).translate(texto[:MAX_CHARS])
    except Exception:
        return texto


def extraer_campo(resultado: dict, campo: str, etiqueta: str) -> str:
    valor = resultado.get(campo)
    if not valor or not isinstance(valor, list) or not valor[0].strip():
        return f"No hay información de {etiqueta} en esta etiqueta."
    return valor[0]


def consultar_fda(nombre_en: str) -> dict | None:
    estrategias = [
        f'openfda.generic_name:"{nombre_en}"+openfda.brand_name:"{nombre_en}"',
        f'openfda.generic_name:"{nombre_en}"',
        f'openfda.brand_name:"{nombre_en}"',
    ]
    for query in estrategias:
        url = f"{FDA_BASE_URL}?search={query}&limit=1"
        try:
            respuesta = requests.get(url, timeout=10)
            respuesta.raise_for_status()
            datos = respuesta.json()
            if "results" in datos:
                return datos["results"][0]
        except requests.exceptions.HTTPError:
            if respuesta.status_code == 404:
                continue
            return None
        except requests.exceptions.RequestException:
            return None
    return None

# ─── Interfaz Gráfica ─────────────────────────────────────────────────────────

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Buscador de Medicamentos FDA")
        self.geometry("750x650")
        self.resizable(True, True)
        self.configure(bg="#f5f5f5")
        self._build_ui()

    def _build_ui(self):
        # ── Encabezado ──
        header = tk.Frame(self, bg="#1a73e8", pady=14)
        header.pack(fill="x")
        tk.Label(
            header,
            text="Buscador de Información Clínica FDA",
            font=("Segoe UI", 16, "bold"),
            bg="#1a73e8", fg="white"
        ).pack()
        tk.Label(
            header,
            text="Consulta indicaciones, alertas, sobredosis e interacciones",
            font=("Segoe UI", 9),
            bg="#1a73e8", fg="#cce0ff"
        ).pack()

        # ── Barra de búsqueda ──
        search_frame = tk.Frame(self, bg="#f5f5f5", pady=14, padx=20)
        search_frame.pack(fill="x")

        tk.Label(
            search_frame,
            text="Nombre del medicamento:",
            font=("Segoe UI", 10),
            bg="#f5f5f5", fg="#333"
        ).pack(anchor="w")

        input_row = tk.Frame(search_frame, bg="#f5f5f5")
        input_row.pack(fill="x", pady=(4, 0))

        self.entry = tk.Entry(
            input_row,
            font=("Segoe UI", 12),
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground="#c0c0c0",
            highlightcolor="#1a73e8",
            bg="white"
        )
        self.entry.pack(side="left", fill="x", expand=True, ipady=7, padx=(0, 10))
        self.entry.bind("<Return>", lambda e: self._iniciar_busqueda())

        self.btn_buscar = tk.Button(
            input_row,
            text="Buscar",
            font=("Segoe UI", 10, "bold"),
            bg="#1a73e8", fg="white",
            relief="flat", bd=0,
            padx=18, pady=7,
            cursor="hand2",
            activebackground="#1558b0",
            activeforeground="white",
            command=self._iniciar_busqueda
        )
        self.btn_buscar.pack(side="left")

        # ── Estado / progreso ──
        self.lbl_estado = tk.Label(
            self, text="",
            font=("Segoe UI", 9, "italic"),
            bg="#f5f5f5", fg="#666"
        )
        self.lbl_estado.pack(pady=(0, 4))

        self.progress = ttk.Progressbar(self, mode="indeterminate", length=200)

        # ── Notebook con pestañas ──
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TNotebook", background="#f5f5f5", borderwidth=0)
        style.configure("TNotebook.Tab", font=("Segoe UI", 9), padding=[12, 5])
        style.map("TNotebook.Tab", background=[("selected", "white")])

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=20, pady=(0, 10))

        self.tabs = {}
        secciones = [
            ("Indicaciones", "indicaciones"),
            ("Sobredosis",   "sobredosis"),
            ("Alertas",      "alertas"),
            ("Interacciones","interacciones"),
        ]
        for titulo, key in secciones:
            frame = tk.Frame(self.notebook, bg="white")
            self.notebook.add(frame, text=titulo)
            txt = scrolledtext.ScrolledText(
                frame,
                wrap="word",
                font=("Segoe UI", 10),
                relief="flat",
                bd=0,
                bg="white",
                fg="#222",
                padx=14, pady=12,
                state="disabled"
            )
            txt.pack(fill="both", expand=True)
            self.tabs[key] = txt

        # ── Pie de página ──
        tk.Label(
            self,
            text="Fuente: FDA Open Data (fda.gov)  |  Solo fines informativos.",
            font=("Segoe UI", 8),
            bg="#f5f5f5", fg="#999"
        ).pack(pady=(0, 8))

    # ─── Lógica de búsqueda ───────────────────────────────────────────────────

    def _iniciar_busqueda(self):
        nombre = self.entry.get().strip()
        if not nombre:
            self._set_estado("Ingresa el nombre de un medicamento.", color="#c0392b")
            return
        self.btn_buscar.config(state="disabled")
        self._set_estado("Traduciendo nombre al inglés...", color="#555")
        self.progress.pack(pady=(0, 6))
        self.progress.start(10)
        self._limpiar_tabs()
        threading.Thread(target=self._buscar, args=(nombre,), daemon=True).start()

    def _buscar(self, nombre_es: str):
        try:
            nombre_en = traducir(nombre_es, source="es", target="en")
            self._set_estado(f"Consultando FDA para: {nombre_en.upper()}...", color="#555")

            resultado = consultar_fda(nombre_en)

            if resultado is None:
                self._set_estado(
                    "No se encontró el medicamento. Intenta con el nombre genérico.",
                    color="#c0392b"
                )
                return

            nombre_oficial = resultado.get("openfda", {}).get("generic_name", [nombre_en])[0].title()
            self._set_estado(f"Traduciendo resultados para: {nombre_oficial}...", color="#555")

            indicaciones  = traducir(extraer_campo(resultado, "indications_and_usage", "indicaciones"))
            sobredosis    = traducir(extraer_campo(resultado, "overdosage",             "sobredosis"))
            alertas       = traducir(extraer_campo(resultado, "warnings",               "alertas"))
            interacciones = traducir(extraer_campo(resultado, "drug_interactions",      "interacciones"))

            self.after(0, self._mostrar_resultados, nombre_oficial, indicaciones, sobredosis, alertas, interacciones)
        except Exception as e:
            self._set_estado(f"Error inesperado: {e}", color="#c0392b")
        finally:
            self.after(0, self._finalizar)

    def _mostrar_resultados(self, nombre, indicaciones, sobredosis, alertas, interacciones):
        datos = {
            "indicaciones":  indicaciones,
            "sobredosis":    sobredosis,
            "alertas":       alertas,
            "interacciones": interacciones,
        }
        for key, txt_widget in self.tabs.items():
            txt_widget.config(state="normal")
            txt_widget.delete("1.0", "end")
            txt_widget.insert("end", datos[key])
            txt_widget.config(state="disabled")
        self._set_estado(f"Resultados para: {nombre}", color="#1a7340")

    def _limpiar_tabs(self):
        for txt_widget in self.tabs.values():
            txt_widget.config(state="normal")
            txt_widget.delete("1.0", "end")
            txt_widget.config(state="disabled")

    def _set_estado(self, msg: str, color: str = "#555"):
        self.after(0, lambda: self.lbl_estado.config(text=msg, fg=color))

    def _finalizar(self):
        self.progress.stop()
        self.progress.pack_forget()
        self.btn_buscar.config(state="normal")


# ─── Punto de entrada ─────────────────────────────────────────────────────────

if __name__ == "__main__":
    app = App()
    app.mainloop()