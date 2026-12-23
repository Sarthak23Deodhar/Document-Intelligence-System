import os
import customtkinter as ctk
from tkinter import filedialog, messagebox

from core import process_document


class DocumentIntelligenceApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Document Intelligence System")
        self.geometry("800x600")
        ctk.set_appearance_mode("System")
        ctk.set_default_color_theme("blue")

        self.selected_file_path = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self.file_frame = ctk.CTkFrame(self)
        self.file_frame.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="ew")
        self.file_frame.grid_columnconfigure(1, weight=1)

        self.btn_browse = ctk.CTkButton(self.file_frame, text="Browse File", command=self.browse_file)
        self.btn_browse.grid(row=0, column=0, padx=10, pady=10)

        self.lbl_file_path = ctk.CTkLabel(self.file_frame, text="No file selected")
        self.lbl_file_path.grid(row=0, column=1, padx=10, pady=10, sticky="w")

        self.query_frame = ctk.CTkFrame(self)
        self.query_frame.grid(row=1, column=0, padx=20, pady=10, sticky="ew")
        self.query_frame.grid_columnconfigure(0, weight=1)

        self.entry_query = ctk.CTkEntry(
            self.query_frame,
            placeholder_text="Enter your query here (e.g., 'Summarize this document')",
        )
        self.entry_query.grid(row=0, column=0, padx=10, pady=10, sticky="ew")
        self.entry_query.bind("<Return>", lambda event: self.submit_query())

        self.btn_submit = ctk.CTkButton(self.query_frame, text="Submit Query", command=self.submit_query)
        self.btn_submit.grid(row=0, column=1, padx=10, pady=10)

        self.output_textbox = ctk.CTkTextbox(self, state="disabled", wrap="word", font=("Consolas", 14))
        self.output_textbox.grid(row=2, column=0, padx=20, pady=(10, 20), sticky="nsew")

    def browse_file(self):
        file_path = filedialog.askopenfilename(
            title="Select a Document",
            filetypes=[
                ("All Supported Files", "*.pdf *.csv *.xls *.xlsx"),
                ("PDF Files", "*.pdf"),
                ("CSV Files", "*.csv"),
                ("Excel Files", "*.xls *.xlsx"),
            ],
        )
        if file_path:
            self.selected_file_path = file_path
            self.lbl_file_path.configure(text=os.path.basename(file_path))

    def _set_output(self, text: str):
        self.output_textbox.configure(state="normal")
        self.output_textbox.delete("1.0", "end")
        self.output_textbox.insert("end", text)
        self.output_textbox.configure(state="disabled")

    def submit_query(self):
        if not self.selected_file_path:
            messagebox.showwarning("Warning", "Please select a file first.")
            return

        query = self.entry_query.get().strip()
        if not query:
            messagebox.showwarning("Warning", "Please enter a query.")
            return

        self._set_output("Processing...\n")
        self.update_idletasks()

        try:
            result_dict = process_document(self.selected_file_path, query)

            output_text = (
                "--- Document Intelligence Result ---\n\n"
                f"File Type:       {result_dict['File Type']}\n"
                f"Original Query:  {result_dict['Original Query']}\n"
                f"Corrected Query: {result_dict['Corrected Query']}\n"
                f"Detected Intent: {result_dict['Detected Intent']}\n"
                f"{'-' * 40}\n\n"
                f"Result:\n{result_dict['Result']}\n"
            )
            self._set_output(output_text)
        except Exception as e:
            self._set_output(f"An error occurred:\n{str(e)}")


if __name__ == "__main__":
    app = DocumentIntelligenceApp()
    app.mainloop()
