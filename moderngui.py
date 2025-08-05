import tkinter as tk
from tkinter import ttk
import asyncio
import threading
import queue
import math
from swarm import SwarmUav # Değiştirilmedi, olduğu gibi kullanılıyor

# --- Global Değişkenler ---
gui_queue = queue.Queue()
suru = SwarmUav()
async_loop = None

# --- Modern Stil ve Renk Paleti ---
# Tasarımı daha da iyileştirmek için renklerde ve fontlarda ince ayarlar yapıldı.
BG_COLOR = "#1E1E1E"
FG_COLOR = "#E1E1E1" # Daha parlak bir ön plan rengi
FRAME_BG = "#252526"
FRAME_BORDER = "#3E3E3E"
INPUT_BG = "#3C3C3C"
BUTTON_BG = "#3A3D41"
BUTTON_FG = "#FFFFFF"
BUTTON_HOVER_BG = "#4A4A4E"
ACCENT_COLOR = "#007ACC"
ACCENT_HOVER_COLOR = "#0095FF"
LEADER_COLOR = "#10A37F" # Lider için daha canlı bir renk
LEADER_BG_COLOR = "#2A3A3A" # Lider kartı için arka plan rengi
ERROR_COLOR = "#F44747"
SUCCESS_COLOR = "#4CAF50"
WARNING_COLOR = "#FFC107"
STATUS_FG = "#A9A9A9"

FONT_UI = ("Segoe UI", 10)
FONT_BOLD = ("Segoe UI", 10, "bold")
FONT_HEADER = ("Segoe UI", 13, "bold")
FONT_STATUS = ("Segoe UI", 9)

# --- Asyncio Dünyası (Arka Plan Thread'inde Çalışacak) ---
# Bu bölüm değiştirilmedi.
async def read_position_velocity_async(i):
    """Drone'dan pozisyon okur ve kuyruğa atar."""
    try:
        async for position in suru.get_drones(i).telemetry.position_velocity_ned():
            pos = position.position
            pos_str = f"N:{pos.north_m:.2f}, E:{pos.east_m:.2f}, D:{pos.down_m:.2f}"
            gui_queue.put(f"update_{i}_pos_{pos_str}")
    except Exception as e:
        gui_queue.put(f"status_error_Drone {i+1} pozisyon akışı hatası: {e}")

async def read_yaw_async(i):
    """Drone'dan yaw okur ve kuyruğa atar."""
    try:
        async for attitude in suru.get_drones(i).telemetry.attitude_euler():
            gui_queue.put(f"update_{i}_yaw_{attitude.yaw_deg:.2f}")
    except Exception as e:
        gui_queue.put(f"status_error_Drone {i+1} yaw akışı hatası: {e}")
        
async def read_in_air_async(i):
    """Drone'un havada olup olmadığını kontrol eder."""
    try:
        async for in_air in suru.get_drones(i).telemetry.in_air():
            status = "Havada" if in_air else "Yerde"
            gui_queue.put(f"update_{i}_air_{status}")
    except Exception as e:
        gui_queue.put(f"status_error_Drone {i+1} hava durumu okuma hatası: {e}")
        
async def read_armed_async(i):
    """Drone'un arm durumunu kontrol eder."""
    try:
        async for is_armed in suru.get_drones(i).telemetry.armed():
            status = "Arm Edildi" if is_armed else "Arm Edilmedi"
            gui_queue.put(f"update_{i}_arm_{status}")
    except Exception as e:
        gui_queue.put(f"status_error_Drone {i+1} arm durumu okuma hatası: {e}")


async def connect_and_setup_drone_async():
    """Yeni bir drone bağlar ve veri okuma görevlerini başlatır."""
    drone_index = suru.get_connected_drone_count()
    port_to_use = 14581 + drone_index
    address = f"udp://127.0.0.1:{port_to_use}"
    
    gui_queue.put(f"status_info_{address} adresine bağlanılıyor...")
    try:
        await suru.connect_drone(f"udp://127.0.0.1:{port_to_use}", 14581, drone_index)
        
        asyncio.create_task(read_position_velocity_async(drone_index))
        asyncio.create_task(read_yaw_async(drone_index))
        asyncio.create_task(read_in_air_async(drone_index))
        asyncio.create_task(read_armed_async(drone_index))
        
        gui_queue.put(f"create_{drone_index}")
        gui_queue.put(f"status_success_Drone {drone_index + 1} başarıyla bağlandı.")
    except Exception as e:
        error_message = f"Hata: Drone {drone_index + 1} bağlanamadı. Simülatör çalışıyor mu? - {e}"
        gui_queue.put(f"status_error_{error_message}")

def run_async_loop(loop):
    """Asyncio event loop'unu bu thread'de çalıştırır."""
    asyncio.set_event_loop(loop)
    try:
        loop.run_forever()
    finally:
        loop.close()

# --- Tkinter Dünyası (Ana Thread'de Çalışacak) ---

class PlaceholderEntry(ttk.Entry):
    """İçinde ipucu metni (placeholder) gösteren Entry bileşeni."""
    def __init__(self, container, placeholder, *args, **kwargs):
        super().__init__(container, *args, style="TEntry", **kwargs)
        self.placeholder = placeholder
        self.placeholder_color = 'grey'
        self.default_fg_color = self['foreground']
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)
        self.put_placeholder()

    def put_placeholder(self):
        self.insert(0, self.placeholder)
        self['foreground'] = self.placeholder_color

    def _on_focus_in(self, event):
        if self.get() == self.placeholder:
            self.delete(0, "end")
            self['foreground'] = self.default_fg_color

    def _on_focus_out(self, event):
        if not self.get():
            self.put_placeholder()

class DroneUI:
    """Her bir drone için GUI kartını yöneten sınıf. Tasarım ve düzen iyileştirildi."""
    def __init__(self, parent_frame, drone_index, app_instance):
        self.drone_index = drone_index
        self.app = app_instance
        self.is_leader = False
        self.arm_status = "Bilinmiyor"
        self.air_status = "Bilinmiyor"
        self.is_following = False
        
        self.drone_frame = ttk.Frame(parent_frame, style="Card.TFrame")
        
        self.content_frame = ttk.Frame(self.drone_frame, style="CardInner.TFrame", padding=15)
        self.content_frame.pack(fill=tk.BOTH, expand=True)

        # --- Başlık ve Durum ---
        header_frame = ttk.Frame(self.content_frame, style="CardInner.TFrame")
        header_frame.pack(fill=tk.X, pady=(0, 10))
        self.frame_title = ttk.Label(header_frame, text=f"DRONE {drone_index + 1}", style="Header.TLabel")
        self.frame_title.pack(side=tk.LEFT, anchor='w')
        self.status_label = ttk.Label(header_frame, text="Bağlanıyor...", style="Status.TLabel", anchor='e')
        self.status_label.pack(side=tk.RIGHT, anchor='e')

        # --- Telemetri Verileri ---
        telemetry_frame = ttk.Frame(self.content_frame, style="CardInner.TFrame")
        telemetry_frame.pack(fill=tk.X, pady=(0, 10))
        telemetry_frame.grid_columnconfigure(1, weight=1)
        ttk.Label(telemetry_frame, text="Pozisyon:", style="TelemetryLabel.TLabel").grid(row=0, column=0, sticky='w', padx=(0,10))
        self.postext = ttk.Label(telemetry_frame, text="N/A", style="TLabel")
        self.postext.grid(row=0, column=1, sticky='w')
        ttk.Label(telemetry_frame, text="Yönelim:", style="TelemetryLabel.TLabel").grid(row=1, column=0, sticky='w', padx=(0,10))
        self.yawtext = ttk.Label(telemetry_frame, text="N/A", style="TLabel")
        self.yawtext.grid(row=1, column=1, sticky='w')
        
        ttk.Separator(self.content_frame, orient='horizontal').pack(fill='x', pady=10)

        # --- Kontrol Butonları ---
        controls_frame = ttk.Frame(self.content_frame, style="CardInner.TFrame")
        controls_frame.pack(fill=tk.X)
        controls_frame.grid_columnconfigure((0, 1), weight=1)
        ttk.Button(controls_frame, text="✔ Arm", command=self.arm_drone, style="Success.TButton").grid(row=0, column=0, sticky="ew", padx=(0, 5), pady=2)
        ttk.Button(controls_frame, text="✖ Disarm", command=self.disarm_drone, style="Error.TButton").grid(row=0, column=1, sticky="ew", padx=(5, 0), pady=2)
        ttk.Button(controls_frame, text="▼ Land", command=self.land_drone).grid(row=1, column=0, sticky="ew", padx=(0, 5), pady=2)
        ttk.Button(controls_frame, text="⌂ RTL", command=self.return_drone).grid(row=1, column=1, sticky="ew", padx=(5, 0), pady=2)

        # --- Takeoff ---
        takeoff_frame = ttk.Frame(self.content_frame, style="CardInner.TFrame")
        takeoff_frame.pack(fill=tk.X, pady=(10, 0))
        takeoff_frame.grid_columnconfigure(1, weight=1)
        self.entry_altitude = PlaceholderEntry(takeoff_frame, "İrtifa (m)")
        self.entry_altitude.grid(row=0, column=1, sticky="ew", padx=(5,0))
        ttk.Button(takeoff_frame, text="▲ Takeoff", command=self.takeoff_drone, style="Accent.TButton").grid(row=0, column=0, sticky="ew")

        # --- Lider ve Takip ---
        ttk.Separator(self.content_frame, orient='horizontal').pack(fill='x', pady=10)
        ttk.Button(self.content_frame, text="★ Lider Yap", command=self.make_leader).pack(fill=tk.X, pady=2)
        follow_frame = ttk.Frame(self.content_frame, style="CardInner.TFrame")
        follow_frame.pack(fill=tk.X, pady=(5,0))
        follow_frame.grid_columnconfigure((0, 1, 2), weight=1)
        self.x_body = PlaceholderEntry(follow_frame, "X (m)")
        self.x_body.grid(row=0, column=0, sticky="ew", padx=(0, 2))
        self.y_body = PlaceholderEntry(follow_frame, "Y (m)")
        self.y_body.grid(row=0, column=1, sticky="ew", padx=(2, 2))
        self.z_body = PlaceholderEntry(follow_frame, "Z (m)")
        self.z_body.grid(row=0, column=2, sticky="ew", padx=(2, 0))
        self.follow_button = ttk.Button(self.content_frame, text="Takibi Başlat", command=self.toggle_following, style="Accent.TButton")
        self.follow_button.pack(fill=tk.X, pady=(5,0))

    def run_async(self, coro):
        if async_loop and async_loop.is_running():
            asyncio.run_coroutine_threadsafe(coro, async_loop)
        else:
            self.app.update_status("Hata: Async döngüsü çalışmıyor.", "error")

    def update_arm_status(self, status):
        self.arm_status = status
        self._update_combined_status()

    def update_air_status(self, status):
        self.air_status = status
        self._update_combined_status()

    def _update_combined_status(self):
        display_status = "Bilinmiyor"
        if self.air_status == "Havada": display_status = "Havada"
        elif self.arm_status == "Arm Edildi": display_status = "Arm Edildi"
        elif self.air_status == "Yerde": display_status = "Yerde"
        elif self.arm_status == "Arm Edilmedi": display_status = "Hazır"
        
        color_map = {
            "Arm Edildi": SUCCESS_COLOR, "Havada": ACCENT_COLOR,
            "Yerde": WARNING_COLOR, "Hazır": FG_COLOR,
            "Bilinmiyor": FG_COLOR, "Bağlanıyor...": FG_COLOR
        }
        self.status_label.config(text=f"● {display_status}", foreground=color_map.get(display_status, FG_COLOR))

    def set_leader_style(self, is_leader):
        self.is_leader = is_leader
        style = "Leader.TFrame" if is_leader else "Card.TFrame"
        inner_style = "LeaderInner.TFrame" if is_leader else "CardInner.TFrame"
        title_text = f"DRONE {self.drone_index + 1}"
        
        if is_leader:
            title_text += " ★ LİDER"
            self.frame_title.config(style="LeaderHeader.TLabel")
        else:
            self.frame_title.config(style="Header.TLabel")
        
        self.drone_frame.config(style=style)
        self.content_frame.config(style=inner_style)
        # İçerideki tüm alt framelerin de stilini değiştirmek gerekir.
        for widget in self.content_frame.winfo_children():
            if isinstance(widget, ttk.Frame):
                widget.config(style=inner_style)
                for sub_widget in widget.winfo_children():
                    # Stil adını değiştirerek tüm alt elemanları (Label, vb.) güncelle
                    # Bu kısım, stil adlandırma kuralına dayanır (örn: LeaderInner.TFrame -> LeaderInner.TLabel)
                    try:
                        new_style_name = inner_style.replace('Frame', sub_widget.winfo_class().replace('T',''))
                        sub_widget.config(style=new_style_name)
                    except tk.TclError:
                        # Eğer ilgili alt stil (örn: LeaderInner.TButton) tanımlı değilse hata vermemesi için
                        pass

        self.frame_title.config(text=title_text)

    def arm_drone(self):
        self.run_async(suru.arm(suru.get_drones(self.drone_index)))
        self.app.update_status(f"Drone {self.drone_index + 1} için ARM komutu gönderildi.", "info")

    def disarm_drone(self):
        self.run_async(suru.disarm(suru.get_drones(self.drone_index)))
        self.app.update_status(f"Drone {self.drone_index + 1} için DISARM komutu gönderildi.", "info")

    def takeoff_drone(self):
        try:
            irtifa_str = self.entry_altitude.get()
            if not irtifa_str or irtifa_str == self.entry_altitude.placeholder:
                self.app.update_status("Hata: Lütfen bir irtifa değeri girin.", "error")
                return
            irtifa = float(irtifa_str)
            self.run_async(suru.takeoff(suru.get_drones(self.drone_index), irtifa))
            self.app.update_status(f"Drone {self.drone_index + 1} için {irtifa}m irtifaya TAKEOFF komutu.", "info")
        except ValueError:
            self.app.update_status("Hata: Geçersiz irtifa değeri.", "error")

    def land_drone(self):
        self.run_async(suru.land(suru.get_drones(self.drone_index)))
        self.app.update_status(f"Drone {self.drone_index + 1} için LAND komutu gönderildi.", "info")

    def return_drone(self):
        self.run_async(suru.return_to_launch(suru.get_drones(self.drone_index)))
        self.app.update_status(f"Drone {self.drone_index + 1} için RTL komutu gönderildi.", "info")
        
    def make_leader(self):
        suru.make_leader(self.drone_index)
        gui_queue.put(f"leader_{self.drone_index}")
        self.app.update_status(f"Drone {self.drone_index + 1} lider olarak atandı.", "success")

    def toggle_following(self):
        if not self.is_following:
            try:
                x_str = self.x_body.get(); y_str = self.y_body.get(); z_str = self.z_body.get()
                is_x_invalid = not x_str or x_str == self.x_body.placeholder
                is_y_invalid = not y_str or y_str == self.y_body.placeholder
                is_z_invalid = not z_str or z_str == self.z_body.placeholder
                if is_x_invalid or is_y_invalid or is_z_invalid:
                     self.app.update_status("Hata: Lütfen X, Y ve Z ofset değerlerini girin.", "error")
                     return
                x = float(x_str); y = float(y_str); z = float(z_str)
                self.run_async(suru.leader_based_following_start_gnss(suru.get_drones(self.drone_index), x, y, z))
                self.app.update_status(f"Drone {self.drone_index + 1} takibe başladı (X:{x}, Y:{y}, Z:{z}).", "info")
                self.is_following = True
                self.follow_button.config(text="Takibi Durdur", style="Error.TButton")
            except ValueError:
                self.app.update_status("Hata: Geçersiz ofset değerleri.", "error")
        else:
            self.run_async(suru.following_stop(suru.get_drones(self.drone_index)))
            self.app.update_status(f"Drone {self.drone_index + 1} takibi durdurdu.", "info")
            self.is_following = False
            self.follow_button.config(text="Takibi Başlat", style="Accent.TButton")

class DroneControlApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Sürü Kontrol Arayüzü")
        self.root.geometry("1200x800")
        self.root.minsize(600, 500)
        self.root.configure(bg=BG_COLOR)
        
        self.drone_uis = {}
        self.setup_styles()
        self.create_widgets()
        
        self.root.bind("<Configure>", self.on_resize)
        self._resize_job = None

    def setup_styles(self):
        style = ttk.Style(self.root)
        style.theme_use('clam')
        
        style.configure('.', background=BG_COLOR, foreground=FG_COLOR, font=FONT_UI, borderwidth=0)
        style.configure('TFrame', background=BG_COLOR)
        
        # Genel Label Stilleri
        style.configure('TLabel', background=FRAME_BG, foreground=FG_COLOR, padding=5)
        style.configure('TelemetryLabel.TLabel', foreground=STATUS_FG, font=FONT_STATUS, background=FRAME_BG)
        style.configure('Header.TLabel', font=FONT_HEADER, foreground=FG_COLOR, background=FRAME_BG)
        style.configure('Status.TLabel', font=FONT_STATUS, background=FRAME_BG)

        # Lider Kartı için Özel Stiller
        style.configure('LeaderInner.TFrame', background=LEADER_BG_COLOR)
        style.configure('LeaderHeader.TLabel', font=FONT_HEADER, foreground=LEADER_COLOR, background=LEADER_BG_COLOR)
        style.configure('LeaderInner.TLabel', background=LEADER_BG_COLOR, foreground=FG_COLOR)
        style.configure('LeaderInner.TelemetryLabel.TLabel', background=LEADER_BG_COLOR, foreground=STATUS_FG)
        style.configure('LeaderInner.Status.TLabel', background=LEADER_BG_COLOR)


        style.configure('TButton', background=BUTTON_BG, foreground=BUTTON_FG, font=FONT_BOLD, borderwidth=0, relief=tk.FLAT, padding=8)
        style.map('TButton', background=[('active', BUTTON_HOVER_BG)])
        
        style.configure('Accent.TButton', background=ACCENT_COLOR, foreground=BUTTON_FG)
        style.map('Accent.TButton', background=[('active', ACCENT_HOVER_COLOR)])
        
        style.configure('Success.TButton', background=SUCCESS_COLOR, foreground=BUTTON_FG)
        style.map('Success.TButton', background=[('active', '#58D68D')])

        style.configure('Error.TButton', background=ERROR_COLOR, foreground=BUTTON_FG)
        style.map('Error.TButton', background=[('active', '#E74C3C')])

        style.configure('TEntry', fieldbackground=INPUT_BG, foreground=FG_COLOR, insertbackground=FG_COLOR,
                        bordercolor=FRAME_BORDER, lightcolor=FRAME_BORDER, darkcolor=FRAME_BORDER, borderwidth=2, relief=tk.FLAT)
        style.map('TEntry', bordercolor=[('focus', ACCENT_COLOR)], relief=[('focus', tk.SOLID)])
        
        style.configure('Card.TFrame', background=FRAME_BG, relief=tk.SOLID, borderwidth=1, bordercolor=FRAME_BORDER)
        style.configure('Leader.TFrame', background=LEADER_BG_COLOR, bordercolor=LEADER_COLOR, borderwidth=2)
        style.configure('CardInner.TFrame', background=FRAME_BG)

        style.configure("Vertical.TScrollbar", gripcount=0, relief="flat", background=BG_COLOR, troughcolor=FRAME_BG, bordercolor=BG_COLOR)
        style.map("Vertical.TScrollbar", background=[("active", BUTTON_HOVER_BG)])

    def create_widgets(self):
        top_frame = ttk.Frame(self.root, padding=(15, 10), style='TFrame')
        top_frame.pack(fill=tk.X, side=tk.TOP)
        
        self.connect_button = ttk.Button(top_frame, text="✚ Yeni Drone Bağla", command=self.connect_button_action, style="Accent.TButton")
        self.connect_button.pack(side=tk.LEFT, padx=(0, 10))
        
        info_frame = ttk.Frame(top_frame, style='TFrame')
        info_frame.pack(side=tk.LEFT, padx=10)
        self.drone_count_label = ttk.Label(info_frame, text="Bağlı Drone: 0", background=BG_COLOR, font=FONT_UI)
        self.drone_count_label.pack(side=tk.LEFT)
        self.leader_status_label = ttk.Label(info_frame, text="Lider: Atanmadı", background=BG_COLOR, font=FONT_UI)
        self.leader_status_label.pack(side=tk.LEFT, padx=20)

        canvas_frame = ttk.Frame(self.root, style='TFrame')
        canvas_frame.pack(fill=tk.BOTH, expand=True, pady=5, padx=5)
        
        self.canvas = tk.Canvas(canvas_frame, bg=BG_COLOR, highlightthickness=0)
        scrollbar = ttk.Scrollbar(canvas_frame, orient="vertical", command=self.canvas.yview, style="Vertical.TScrollbar")
        self.scrollable_frame = ttk.Frame(self.canvas, style='TFrame', padding=10)

        self.scrollable_frame.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas_window = self.canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=scrollbar.set)
        
        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        self.status_bar = ttk.Label(self.root, text="Arayüz başlatıldı.", anchor='w', padding=(15, 5), background=FRAME_BG, foreground=STATUS_FG, font=FONT_STATUS)
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)

    def on_resize(self, event=None):
        """Pencere yeniden boyutlandırıldığında yeniden çizim işini zamanlar."""
        if self._resize_job:
            self.root.after_cancel(self._resize_job)
        self._resize_job = self.root.after(50, self.redraw_drone_flow)

    def redraw_drone_flow(self):
        """
        ULTRA-HASSAS RESPONSIVE DÜZENLEME: Drone kartlarını satır bazında ortalayarak
        ve aralarındaki boşlukları eşit dağıtarak modern bir web arayüzü gibi davranmasını sağlar.
        """
        if not self.drone_uis or not self.scrollable_frame.winfo_exists():
            return

        container_width = self.canvas.winfo_width()
        # Çok dar pencerelerde çizim yapmayı atla
        if container_width < 100:
            for ui in self.drone_uis.values():
                ui.drone_frame.place_forget()
            return
            
        # Canvas'ın içindeki frame'in genişliğini canvas'a eşitle
        self.root.update_idletasks()
        self.canvas.itemconfig(self.canvas_window, width=container_width)

        base_padding = 15
        y_offset = base_padding # Üstten boşlukla başla
        
        all_uis = list(self.drone_uis.values())
        start_index = 0
        
        while start_index < len(all_uis):
            row_uis = []
            row_cards_width = 0
            row_height = 0
            
            # --- 1. Adım: Kartları mevcut genişliğe göre satırlara grupla ---
            for i in range(start_index, len(all_uis)):
                ui = all_uis[i]
                # Her kartın güncel boyutunu al
                card_width = ui.drone_frame.winfo_reqwidth()
                card_height = ui.drone_frame.winfo_reqheight()

                # Eğer satırda kart varken yeni kart sığmıyorsa, bu satırı bitir
                if row_uis and (row_cards_width + (len(row_uis) * base_padding) + card_width > container_width):
                    break
                
                row_uis.append(ui)
                row_cards_width += card_width
                row_height = max(row_height, card_height)
            
            # Eğer döngü bittiği halde satır boşsa (tek bir kart bile sığmıyorsa),
            # o kartı tek başına bir satır yap ve devam et.
            if not row_uis and start_index < len(all_uis):
                ui = all_uis[start_index]
                row_uis.append(ui)
                row_cards_width = ui.drone_frame.winfo_reqwidth()
                row_height = ui.drone_frame.winfo_reqheight()
                start_index += 1
            else:
                start_index += len(row_uis)

            # --- 2. Adım: Satırı ortalamak için başlangıç X pozisyonunu hesapla ---
            # Satırın toplam genişliği = kartların genişliği + aralarındaki boşluklar
            total_row_width = row_cards_width + (len(row_uis) - 1) * base_padding
            # Başlangıç pozisyonu = (Toplam alan - Satır genişliği) / 2
            x_offset = max(base_padding / 2, (container_width - total_row_width) / 2)

            # --- 3. Adım: Satırdaki kartları hesaplanan pozisyonlara yerleştir ---
            for ui in row_uis:
                ui.drone_frame.place(x=x_offset, y=y_offset)
                # Bir sonraki kart için X pozisyonunu güncelle
                x_offset += ui.drone_frame.winfo_reqwidth() + base_padding
            
            # --- 4. Adım: Bir sonraki satır için Y pozisyonunu güncelle ---
            if row_height > 0:
                y_offset += row_height + base_padding

        # --- 5. Adım: Canvas'ın kaydırma alanını tüm içeriği kapsayacak şekilde güncelle ---
        self.scrollable_frame.config(height=y_offset)


    def connect_button_action(self):
        if async_loop:
            asyncio.run_coroutine_threadsafe(connect_and_setup_drone_async(), async_loop)
        else:
            self.update_status("Hata: Async altyapısı başlatılamadı.", "error")
            
    def update_status(self, message, msg_type="info"):
        color_map = {"info": STATUS_FG, "success": SUCCESS_COLOR, "error": ERROR_COLOR, "warning": WARNING_COLOR}
        self.status_bar.config(text=f"ⓘ {message}", foreground=color_map.get(msg_type, STATUS_FG))

    def check_queue(self):
        """Kuyruğu kontrol eder ve GUI güncellemelerini yapar."""
        try:
            while True:
                message = gui_queue.get_nowait()
                parts = message.split('_', 2)
                
                try:
                    command = parts[0]
                    
                    if command == 'create':
                        drone_index = int(parts[1])
                        if drone_index not in self.drone_uis:
                            self.drone_uis[drone_index] = DroneUI(self.scrollable_frame, drone_index, self)
                            self.root.after(100, self.redraw_drone_flow)
                    
                    elif command == 'update':
                        drone_index = int(parts[1])
                        if drone_index in self.drone_uis:
                            update_key, data = parts[2].split('_', 1)
                            ui = self.drone_uis[drone_index]
                            
                            if update_key == 'pos': ui.postext.config(text=f"{data}")
                            elif update_key == 'yaw': ui.yawtext.config(text=f"{data}°")
                            elif update_key == 'air': ui.update_air_status(data)
                            elif update_key == 'arm': ui.update_arm_status(data)
                    
                    elif command == 'leader':
                        leader_index = int(parts[1])
                        self.leader_status_label.config(text=f"Lider: DRONE {leader_index + 1}")
                        for idx, ui in self.drone_uis.items():
                            ui.set_leader_style(idx == leader_index)
                    
                    elif command == 'status':
                        msg_type = parts[1]
                        status_text = parts[2]
                        self.update_status(status_text, msg_type)

                    self.drone_count_label.config(text=f"Bağlı Drone: {suru.get_connected_drone_count()}")

                except (IndexError, ValueError) as e:
                    print(f"Hatalı formatta mesaj işlenemedi: '{message}' - Hata: {e}")

        except queue.Empty:
            pass
        finally:
            self.root.after(100, self.check_queue)

# --- Ana Program Başlangıcı ---
if __name__ == "__main__":
    root = tk.Tk()
    app = DroneControlApp(root)

    async_loop = asyncio.new_event_loop()
    thread = threading.Thread(target=run_async_loop, args=(async_loop,), daemon=True)
    thread.start()

    root.after(100, app.check_queue)
    root.mainloop()
