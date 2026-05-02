import customtkinter as ctk


class ModernInputWindow(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Modern Input Window")
        self.geometry("360x240")
        self.resizable(False, False)

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self._build_ui()

    def _build_ui(self) -> None:
        self.container = ctk.CTkFrame(self, corner_radius=14)
        self.container.pack(fill="both", expand=True, padx=22, pady=22)

        self.text_entry = ctk.CTkEntry(
            self.container,
            placeholder_text="Metin girin...",
            height=38,
            corner_radius=10,
        )
        self.text_entry.pack(fill="x", padx=18, pady=(22, 10))

        self.option_combo = ctk.CTkComboBox(
            self.container,
            values=["Seçenek 1", "Seçenek 2", "Seçenek 3"],
            height=38,
            corner_radius=10,
        )
        self.option_combo.pack(fill="x", padx=18, pady=10)
        self.option_combo.set("Seçenek 1")

        self.submit_button = ctk.CTkButton(
            self.container,
            text="Onayla",
            command=self._handle_submit,
            height=38,
            corner_radius=10,
        )
        self.submit_button.pack(fill="x", padx=18, pady=(10, 22))

    def _handle_submit(self) -> None:
        entry_value = self.text_entry.get()
        combo_value = self.option_combo.get()
        print(f"Entry: {entry_value}")
        print(f"ComboBox: {combo_value}")


def main() -> None:
    app = ModernInputWindow()
    app.mainloop()


if __name__ == "__main__":
    main()
