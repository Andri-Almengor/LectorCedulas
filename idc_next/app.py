"""Standalone desktop application and local diagnostic CLI."""
from __future__ import annotations

import argparse
import asyncio
import json

from core import DemoSession, State, official_readiness


def gui() -> None:
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title("DMS | IDC Next — Laboratorio independiente")
    root.geometry("780x590")
    root.minsize(640, 500)
    root.configure(bg="#202124")
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("TFrame", background="#202124")
    style.configure("TLabel", background="#202124", foreground="#f3f3f3")
    style.configure("TButton", padding=8)
    main = ttk.Frame(root, padding=22)
    main.pack(fill="both", expand=True)
    ttk.Label(main, text="DMS / IDC NEXT", font=("Segoe UI", 21, "bold")).pack(anchor="w")
    ttk.Label(main, text="Laboratorio offline · Sin conexión a Lenel").pack(anchor="w", pady=(4, 14))
    status = tk.StringVar()
    ttk.Label(main, textvariable=status, font=("Segoe UI", 12, "bold")).pack(anchor="w")
    session = DemoSession()
    output = tk.Text(main, height=11, bg="#303134", fg="#f3f3f3", wrap="word",
                     font=("Segoe UI", 11), relief="flat")
    output.pack(fill="both", expand=True, pady=12)

    def render() -> None:
        report = session.report()
        status.set("SIMULACIÓN · " + str(report["state"]))
        output.configure(state="normal")
        output.delete("1.0", "end")
        output.insert("end", "Datos ficticios. No representan una identidad verificada.\n\n")
        for name, value in session.fields.items():
            output.insert("end", f"{name}: {value}\n")
        if session.state is State.CONSENT:
            output.insert("end", "Autorice o rechace la divulgación simulada (30 segundos).")
        output.configure(state="disabled")
        start.configure(state="disabled" if session.state is State.CONSENT else "normal")
        choice_state = "normal" if session.state is State.CONSENT else "disabled"
        allow.configure(state=choice_state)
        deny.configure(state=choice_state)

    def action(fn) -> None:
        try:
            fn()
        except RuntimeError:
            pass
        render()

    controls = ttk.Frame(main)
    controls.pack(fill="x")
    start = ttk.Button(controls, text="Nueva prueba", command=lambda: action(session.start))
    start.pack(side="left", padx=(0, 8))
    allow = ttk.Button(controls, text="Autorizar demo", command=lambda: action(lambda: session.decide(True)))
    allow.pack(side="left", padx=4)
    deny = ttk.Button(controls, text="Rechazar", command=lambda: action(lambda: session.decide(False)))
    deny.pack(side="left", padx=4)
    ttk.Button(controls, text="Limpiar", command=lambda: action(session.reset)).pack(side="left", padx=4)
    ttk.Label(main, text="Lectura IDC real: pendiente de interfaz y perfil oficial autorizado.",
              wraplength=680).pack(anchor="w", pady=(16, 0))

    def tick() -> None:
        before = session.state
        session.expire()
        if before is not session.state:
            render()
        root.after(250, tick)

    render()
    root.after(250, tick)
    root.mainloop()


def main() -> int:
    parser = argparse.ArgumentParser(description="IDC Next: laboratorio independiente, sin escritura a producción.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true")
    mode.add_argument("--readiness", action="store_true")
    mode.add_argument("--ports", action="store_true")
    mode.add_argument("--crypto-demo", action="store_true")
    mode.add_argument("--crypto-denied-demo", action="store_true")
    mode.add_argument("--reference-check", action="store_true")
    mode.add_argument("--transport-demo", action="store_true")
    mode.add_argument("--transport-denied-demo", action="store_true")
    mode.add_argument("--port")
    parser.add_argument("--consent", action="store_true", help="Titular presente autoriza inspección QR local.")
    ble_mode = parser.add_mutually_exclusive_group()
    ble_mode.add_argument("--observe-ble", action="store_true", help="Observa solamente el servicio anunciado.")
    ble_mode.add_argument("--inspect-gatt", action="store_true", help="Conecta y examina metadatos GATT.")
    ble_mode.add_argument("--session-preflight", action="store_true", help="Valida y deriva claves localmente.")
    parser.add_argument("--baudrate", type=int, default=9600)
    args = parser.parse_args()
    if (args.observe_ble or args.inspect_gatt or args.session_preflight) and not args.port:
        parser.error("La prueba BLE/GATT requiere --port")
    if args.port and not args.consent:
        parser.error("--port requiere consentimiento explícito del titular")
    try:
        if args.demo:
            session = DemoSession()
            session.start()
            session.decide(True)
            report = session.report()
        elif args.crypto_demo or args.crypto_denied_demo:
            from session_crypto import simulate_exchange
            report = simulate_exchange(consent=args.crypto_demo)
        elif args.transport_demo or args.transport_denied_demo:
            from fragment_transport import simulate_fragmented_exchange
            report = asyncio.run(simulate_fragmented_exchange(consent=args.transport_demo))
        elif args.reference_check:
            from reference_vectors import check_reference
            report = check_reference()
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0 if report["status"] == "reference_vector_ok" else 2
        elif args.readiness:
            report = official_readiness()
        elif args.ports:
            from serial.tools.list_ports import comports
            report = {"ports": [p.device for p in comports()]}
        elif args.port:
            from hardware import capture_com, inspect_gatt, observe_service, parse_engagement
            print("Escanee un QR nuevo autorizado; no se guardará ni mostrará su contenido.", flush=True)
            raw = capture_com(args.port, args.baudrate)
            engagement = parse_engagement(raw)
            report = engagement.report()
            if args.session_preflight:
                from session_crypto import local_preflight
                report.update(local_preflight(raw))
            elif args.inspect_gatt:
                report = asyncio.run(inspect_gatt(engagement, consent=args.consent))
            elif args.observe_ble:
                report["directed_ble_advertisement_observed"] = asyncio.run(observe_service(engagement))
            report["attribute_request_sent"] = False
        else:
            gui()
            return 0
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    except KeyboardInterrupt:
        print("Operación cancelada.")
        return 2
    except ImportError:
        print("Dependencia opcional faltante: instale requirements-hardware.txt.")
        return 2
    except Exception as exc:
        # Do not print exception text: it may contain device or QR information.
        print(json.dumps({"status": "diagnostic_failed", "error_type": type(exc).__name__}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
