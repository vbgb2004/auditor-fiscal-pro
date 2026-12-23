from tkinter import filedialog, messagebox
import customtkinter as ctk
from exportador_sped import gerar_efd_icms_ipi, gerar_efd_contribuicoes


def montar_tela_gerar_sped(area_conteudo, empresa_ativa, competencia_atual):
    if not empresa_ativa:
        ctk.CTkLabel(area_conteudo, text="⚠️ Selecione uma empresa primeiro.", font=("Arial", 16)).pack(pady=50)
        return

    ctk.CTkLabel(
        area_conteudo,
        text="Gerador de Arquivos SPED (EFD ICMS/IPI e EFD Contribuições)",
        font=("Arial", 20, "bold"),
    ).pack(anchor="w", pady=(0, 8))

    barra = ctk.CTkFrame(area_conteudo, fg_color="#1e2022", corner_radius=10)
    barra.pack(fill="x", pady=(0, 14))
    ctk.CTkLabel(barra, text="📅 Competência (AAAA-MM):", font=("Arial", 13, "bold")).pack(side="left", padx=16, pady=12)
    ent_comp = ctk.CTkEntry(barra, width=130, height=34)
    ent_comp.insert(0, competencia_atual if (competencia_atual and competencia_atual != "Todas") else "2026-12")
    ent_comp.pack(side="left", padx=6)

    grid = ctk.CTkFrame(area_conteudo, fg_color="transparent")
    grid.pack(fill="x", pady=6)

    c_icms = ctk.CTkFrame(grid, fg_color="#1e2022", corner_radius=12, border_width=2, border_color="#2b6cb0")
    c_icms.pack(side="left", fill="both", expand=True, padx=8)
    ctk.CTkLabel(c_icms, text="📘 EFD ICMS / IPI (SPED Fiscal)", font=("Arial", 17, "bold"), text_color="#63b3ed").pack(pady=(18, 6))
    cmb_perfil = ctk.CTkComboBox(c_icms, width=140, values=["A", "B", "C"])
    cmb_perfil.set("A")
    cmb_perfil.pack(pady=6)

    def gerar_icms():
        comp = ent_comp.get().strip()
        caminho = filedialog.asksaveasfilename(
            defaultextension=".txt",
            initialfile=f"SPED_FISCAL_{empresa_ativa['cnpj']}_{comp.replace('-', '')}.txt",
            filetypes=[("Texto SPED", "*.txt")],
        )
        if caminho:
            try:
                gerar_efd_icms_ipi(empresa_ativa['codigo_interno'], comp, caminho, cmb_perfil.get())
                txt_prev.delete("1.0", "end")
                with open(caminho, "r", encoding="latin-1") as f:
                    txt_prev.insert("1.0", f.read())
                messagebox.showinfo("Sucesso", f"EFD ICMS/IPI gerado em:\n{caminho}")
            except Exception as e:
                messagebox.showerror("Erro", str(e))

    ctk.CTkButton(c_icms, text="📤 Gerar EFD ICMS / IPI (.txt)", height=38, command=gerar_icms).pack(pady=(8, 18))

    c_pis = ctk.CTkFrame(grid, fg_color="#1e2022", corner_radius=12, border_width=2, border_color="#805ad5")
    c_pis.pack(side="left", fill="both", expand=True, padx=8)
    ctk.CTkLabel(c_pis, text="📗 EFD Contribuições (PIS / COFINS)", font=("Arial", 17, "bold"), text_color="#b794f4").pack(pady=(18, 6))

    def gerar_contrib():
        comp = ent_comp.get().strip()
        caminho = filedialog.asksaveasfilename(
            defaultextension=".txt",
            initialfile=f"EFD_CONTRIBUICOES_{empresa_ativa['cnpj']}_{comp.replace('-', '')}.txt",
            filetypes=[("Texto SPED", "*.txt")],
        )
        if caminho:
            try:
                gerar_efd_contribuicoes(empresa_ativa['codigo_interno'], comp, caminho)
                txt_prev.delete("1.0", "end")
                with open(caminho, "r", encoding="latin-1") as f:
                    txt_prev.insert("1.0", f.read())
                messagebox.showinfo("Sucesso", f"EFD Contribuições gerado em:\n{caminho}")
            except Exception as e:
                messagebox.showerror("Erro", str(e))

    ctk.CTkButton(
        c_pis,
        text="📤 Gerar EFD Contribuições (.txt)",
        height=38,
        fg_color="#6b46c1",
        hover_color="#553c9a",
        command=gerar_contrib,
    ).pack(pady=(24, 18))

    txt_prev = ctk.CTkTextbox(area_conteudo, height=220, font=("Consolas", 11))
    txt_prev.pack(fill="both", expand=True, pady=(10, 0))
