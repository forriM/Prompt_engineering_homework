from __future__ import annotations

import threading
from pathlib import Path
import os

import flet as ft

from .constants import OLLAMA_MODEL
from .llm import build_llm
from .models import JobConfig
from .pipeline import (
    copy_source_tree,
    gather_files,
    process_single_file,
    write_error_log,
)


class AutoDocFletApp:
    def __init__(self, page: ft.Page) -> None:
        self.page = page
        self.page.title = "Auto-Doc AI"
        self.page.padding = 18
        self.page.window_min_width = 900
        self.page.window_min_height = 700
        self.page.scroll = ft.ScrollMode.AUTO

        self.selected_source_dir: Path | None = None
        self.current_job: JobConfig | None = None
        self.cancel_event = threading.Event()
        self.is_running = False

        self.source_text = ft.Text("Nincs mappa kiválasztva", selectable=True)
        self.status_text = ft.Text("Várakozás", selectable=True)

        self.model_info_text = ft.Text(
            f"LLM: Ollama (lokális) — modell: {OLLAMA_MODEL}",
            selectable=True,
        )

        self.docblock_checkbox = ft.Checkbox(
            label="Függvények és osztályok dokumentálása",
            value=True,
        )
        self.inline_checkbox = ft.Checkbox(
            label="Bonyolult logika magyarázata (inline)",
            value=True,
        )
        self.extensive_checkbox = ft.Checkbox(
            label="Extenzív / oktató jellegű kommentelés",
            value=False,
        )

        self.custom_instruction_field = ft.TextField(
            label="Egyedi utasítások",
            multiline=True,
            min_lines=4,
            max_lines=8,
        )

        self.start_button = ft.Button(
            content="Kommentelés indítása",
            on_click=self.on_start,
        )
        self.cancel_button = ft.OutlinedButton(
            content="Folyamat megszakítása",
            disabled=True,
            on_click=self.on_cancel,
        )

        self.picker = ft.FilePicker()
        self.page.services.append(self.picker)

    def show_dialog(self, title: str, message: str) -> None:
        dialog = ft.AlertDialog(
            modal=False,
            title=ft.Text(title),
            content=ft.Text(message),
            actions=[ft.TextButton("OK")],
            actions_alignment=ft.MainAxisAlignment.END,
        )

        def close_dialog(_: ft.ControlEvent) -> None:
            dialog.open = False
            self.page.update()

        dialog.actions[0].on_click = close_dialog
        self.page.dialog = dialog
        dialog.open = True
        self.page.update()

    def set_status(self, text: str) -> None:
        self.status_text.value = text
        self.page.update()

    def set_running(self, running: bool) -> None:
        self.is_running = running
        self.start_button.disabled = running
        self.cancel_button.disabled = not running
        self.page.update()

    def validate_inputs(self) -> tuple[bool, str]:
        if self.selected_source_dir is None:
            return False, "Válassz ki egy érvényes forrásmappát."
        if not self.selected_source_dir.exists() or not self.selected_source_dir.is_dir():
            return False, "Válassz ki egy érvényes forrásmappát."
        return True, ""

    def build_job_config(self) -> JobConfig:
        if self.selected_source_dir is None:
            raise RuntimeError("Forrásmappa nincs kiválasztva")

        return JobConfig(
            source_dir=self.selected_source_dir,
            docblock_enabled=bool(self.docblock_checkbox.value),
            inline_enabled=bool(self.inline_checkbox.value),
            extensive_enabled=bool(self.extensive_checkbox.value),
            custom_instructions=self.custom_instruction_field.value or "",
        )

    def require_job(self) -> JobConfig:
        if self.current_job is None:
            raise RuntimeError("Hiányzik a futási konfiguráció")
        return self.current_job

    def run_pipeline(self) -> None:
        failures: list[tuple[str, str]] = []

        try:
            config = self.require_job()

            self.set_status("Fájlok másolása...")
            target_dir = copy_source_tree(config.source_dir)

            debug_log_path: Path | None = None
            if os.getenv("AUTO_DOC_AI_DEBUG", "").strip().lower() in {"1", "true", "yes", "on"}:
                debug_log_path = target_dir / "debug_llm_log.txt"
                debug_log_path.write_text(
                    "AUTO_DOC_AI debug log\n",
                    encoding="utf-8",
                )

            self.set_status("Forráskód fájlok gyűjtése...")
            files = gather_files(target_dir)
            if not files:
                self.set_status("Nem találtam feldolgozható forráskód fájlt.")
                self.show_dialog("Kész", "Nem volt feldolgozható fájl a mappában.")
                return

            llm = build_llm()
            total = len(files)

            for index, file_path in enumerate(files, start=1):
                if self.cancel_event.is_set():
                    failures.append((str(file_path), "Megszakítva a felhasználó által"))
                    break

                self.set_status(f"Feldolgozás: {file_path.name} ({index}/{total})")
                error = process_single_file(
                    llm=llm,
                    file_path=file_path,
                    config=config,
                    debug_log_path=debug_log_path,
                )
                if error:
                    failures.append((str(file_path), error))

            write_error_log(target_dir=target_dir, failures=failures)

            if self.cancel_event.is_set():
                self.set_status(f"Megszakítva. Részleges eredmény itt: {target_dir}")
                self.show_dialog(
                    "Megszakítva",
                    f"A folyamat megszakadt. Részleges eredmény: {target_dir}",
                )
            else:
                self.set_status(f"Kész. Kimenet: {target_dir}")
                self.show_dialog("Kész", f"Kommentelés befejezve. Kimenet: {target_dir}")
        except Exception as exc:
            self.set_status(f"Hiba: {exc}")
            self.show_dialog("Hiba", f"A folyamat közben hiba történt:\n{exc}")
        finally:
            self.set_running(False)

    async def on_pick_directory(self, _: ft.ControlEvent) -> None:
        if self.is_running:
            return
        selected_path = await self.picker.get_directory_path(
            dialog_title="Forrásmappa kiválasztása"
        )
        if selected_path:
            self.selected_source_dir = Path(selected_path)
            self.source_text.value = str(self.selected_source_dir)
            self.page.update()

    def on_start(self, _: ft.ControlEvent) -> None:
        ok, error = self.validate_inputs()
        if not ok:
            self.show_dialog("Hiányzó beállítás", error)
            return
        if self.is_running:
            self.show_dialog("Folyamat fut", "Már fut egy kommentelési folyamat.")
            return

        self.cancel_event.clear()
        self.current_job = self.build_job_config()
        self.set_running(True)
        self.set_status("Indítás... validáció és másolás")
        self.page.run_thread(self.run_pipeline)

    def on_cancel(self, _: ft.ControlEvent) -> None:
        if not self.is_running:
            return
        self.cancel_event.set()
        self.set_status("Megszakítás kérve. A futó fájl feldolgozása után leáll.")

    def build_view(self) -> ft.Control:
        section1 = ft.Card(
            content=ft.Container(
                padding=16,
                content=ft.Column(
                    controls=[
                        ft.Text(
                            "1) Fájl- és modellbeállítások",
                            size=18,
                            weight=ft.FontWeight.BOLD,
                        ),
                        ft.Row(
                            controls=[
                                ft.Button(
                                    content="Forrásmappa kiválasztása",
                                    icon=ft.Icons.FOLDER_OPEN,
                                    on_click=self.on_pick_directory,
                                ),
                                ft.Container(content=self.source_text, expand=True),
                            ],
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                        self.model_info_text,
                    ],
                    spacing=12,
                ),
            )
        )

        section2 = ft.Card(
            content=ft.Container(
                padding=16,
                content=ft.Column(
                    controls=[
                        ft.Text(
                            "2) Kommentálási szabályok",
                            size=18,
                            weight=ft.FontWeight.BOLD,
                        ),
                        self.docblock_checkbox,
                        self.inline_checkbox,
                        self.extensive_checkbox,
                    ],
                    spacing=8,
                ),
            )
        )

        section3 = ft.Card(
            content=ft.Container(
                padding=16,
                content=ft.Column(
                    controls=[
                        ft.Text(
                            "3) Stílus és egyedi utasítások",
                            size=18,
                            weight=ft.FontWeight.BOLD,
                        ),
                        self.custom_instruction_field,
                    ],
                    spacing=12,
                ),
            )
        )

        section4 = ft.Card(
            content=ft.Container(
                padding=16,
                content=ft.Column(
                    controls=[
                        ft.Text(
                            "4) Végrehajtás",
                            size=18,
                            weight=ft.FontWeight.BOLD,
                        ),
                        ft.Row(
                            controls=[self.start_button, self.cancel_button],
                            spacing=10,
                        ),
                        self.status_text,
                    ],
                    spacing=12,
                ),
            )
        )

        return ft.Column([section1, section2, section3, section4], spacing=10)

    def mount(self) -> None:
        self.page.add(self.build_view())


def app(page: ft.Page) -> None:
    AutoDocFletApp(page).mount()
