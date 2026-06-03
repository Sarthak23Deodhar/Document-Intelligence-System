import pandas as pd
import pdfplumber
from spellchecker import SpellChecker
import customtkinter as ctk
from tkinter import filedialog, messagebox
import os
import re

spell = SpellChecker()

def clean_text(q: str) -> str:
    if not q:
        return ""
    words = q.split()
    corrected_words = []
    for word in words:
        c = spell.correction(word)
        corrected_words.append(c if c else word)
    return " ".join(corrected_words).lower()

def get_intent(q: str) -> str:
    rules = {
        "Summary": ["summarize", "summary", "gist", "tldr", "overview"],
        "Count": ["count", "how many", "total number", "number of"],
        "Sorting": ["sort", "arrange", "order", "highest", "lowest", "top", "bottom"],
        "Aggregation": ["average", "mean", "sum", "total", "max", "min"],
        "Filter": ["filter", "condition"],
        "Analytics": ["analyze", "analytics", "trend", "insight"],
        "Search": ["find", "search", "where", "show", "list"]
    }
    for intent, words in rules.items():
        if any(w in q for w in words):
            return intent
    return "Search"

def parse_spreadsheet(path: str) -> pd.DataFrame:
    try:
        if path.endswith('.csv'):
            return pd.read_csv(path)
        elif path.endswith(('.xls', '.xlsx')):
            return pd.read_excel(path)
    except Exception as e:
        print(f"Spreadsheet error: {e}")
    return pd.DataFrame()

def parse_pdf(path: str) -> str:
    text_out = ""
    try:
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                text = page.extract_text()
                if text:
                    text_out += text + "\n"
    except Exception as e:
        print(f"PDF error: {e}")
    return text_out.lower()

def execute_action(data, intent: str, q_clean: str) -> str:
    if isinstance(data, pd.DataFrame):
        if data.empty: 
            return "Spreadsheet empty or unreadable."
        
        if intent == "Summary":
            return f"Summary: {len(data)} rows, {len(data.columns)} columns. Headers: {', '.join(data.columns)}"
        elif intent == "Count":
            return f"Total rows: {len(data)}"
        elif intent == "Sorting":
            for col in data.columns:
                if col.lower() in q_clean:
                    ascending = "lowest" in q_clean or "bottom" in q_clean
                    try:
                        res = data.sort_values(by=col, ascending=ascending)
                        return f"Sorted by {col} ({'ascending' if ascending else 'descending'}):\n{res.head(10).to_string()}"
                    except Exception:
                        pass
            return "Could not determine which column to sort by or invalid sort operation."
            
        elif intent == "Aggregation":
            for col in data.columns:
                if col.lower() in q_clean:
                    try:
                        if pd.api.types.is_numeric_dtype(data[col]):
                            if "average" in q_clean or "mean" in q_clean:
                                return f"Average of {col}: {data[col].mean()}"
                            elif "sum" in q_clean or "total" in q_clean:
                                return f"Total sum of {col}: {data[col].sum()}"
                            elif "max" in q_clean or "highest" in q_clean:
                                return f"Maximum {col}: {data[col].max()}"
                            elif "min" in q_clean or "lowest" in q_clean:
                                return f"Minimum {col}: {data[col].min()}"
                    except Exception:
                        pass
            return "Could not determine aggregation column or it is not numeric."
            
        elif intent == "Filter":
            nums = re.findall(r'\d+', q_clean)
            if nums:
                num = float(nums[0])
                for col in data.columns:
                    if col.lower() in q_clean and pd.api.types.is_numeric_dtype(data[col]):
                        if "above" in q_clean or "greater" in q_clean or ">" in q_clean:
                            res = data[data[col] > num]
                            return f"Found {len(res)} matching rows for {col} > {num}:\n{res.head(10).to_string()}"
                        elif "below" in q_clean or "less" in q_clean or "<" in q_clean:
                            res = data[data[col] < num]
                            return f"Found {len(res)} matching rows for {col} < {num}:\n{res.head(10).to_string()}"
            
            
            ignore = ["find", "search", "show", "list", "all", "the", "from", "filter"]
            keywords = [w for w in q_clean.split() if len(w) > 2 and w not in ignore]
            if not keywords:
                return f"Preview:\n{data.head(5).to_string()}"
            matches = data.astype(str).apply(lambda x: ' '.join(x).lower(), axis=1)
            res = data[matches.str.contains('|'.join(keywords), case=False, na=False)]
            return f"Filtered {len(res)} matches.\n{res.head(10).to_string()}"

        else:
            ignore = ["find", "search", "show", "list", "all", "the", "from"]
            keywords = [w for w in q_clean.split() if len(w) > 2 and w not in ignore]
            
            if not keywords:
                return f"Preview:\n{data.head(5).to_string()}"
                
            matches = data.astype(str).apply(lambda x: ' '.join(x).lower(), axis=1)
            res = data[matches.str.contains('|'.join(keywords), case=False, na=False)]
            return f"Found {len(res)} matches.\n{res.head(10).to_string()}"

    elif isinstance(data, str):
        if not data: 
            return "PDF empty or unreadable."
            
        if intent == "Summary":
            return data[:400].replace('\n', ' ') + "... [Truncated]"
        elif intent == "Count":
            return f"Total characters: {len(data)}"
        else:
            sentences = [s.strip() for s in data.replace('\n', ' ').split('.') if s]
            ignore = ["find", "search", "show", "list", "where", "are", "the"]
            keywords = [w for w in q_clean.split() if len(w) > 2 and w not in ignore]
            
            matches = [s for s in sentences if any(k in s for k in keywords)]
            if not matches:
                return "No matches found."
            return "Matches found:\n- " + "\n- ".join(matches[:3])

    return "Unsupported data type."

def process_document(file_path: str, raw_query: str) -> dict:
    q_clean = clean_text(raw_query)
    intent = get_intent(q_clean)
    
    if file_path.lower().endswith('.pdf'):
        data = parse_pdf(file_path)
        f_type = "PDF"
    else:
        data = parse_spreadsheet(file_path)
        f_type = "Spreadsheet"
        
    result = execute_action(data, intent, q_clean)
    
    return {
        "File Type": f_type,
        "Original Query": raw_query,
        "Corrected Query": q_clean,
        "Detected Intent": intent,
        "Result": result
    }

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

        self.entry_query = ctk.CTkEntry(self.query_frame, placeholder_text="Enter your query here (e.g., 'Summarize this document')")
        self.entry_query.grid(row=0, column=0, padx=10, pady=10, sticky="ew")
        self.entry_query.bind("<Return>", lambda event: self.submit_query())

        self.btn_submit = ctk.CTkButton(self.query_frame, text="Submit Query", command=self.submit_query)
        self.btn_submit.grid(row=0, column=1, padx=10, pady=10)

        self.output_textbox = ctk.CTkTextbox(self, state="disabled", wrap="word", font=("Consolas", 14))
        self.output_textbox.grid(row=2, column=0, padx=20, pady=(10, 20), sticky="nsew")

    def browse_file(self):
        file_path = filedialog.askopenfilename(
            title="Select a Document",
            filetypes=[("All Supported Files", "*.pdf *.csv *.xls *.xlsx"),
                       ("PDF Files", "*.pdf"),
                       ("CSV Files", "*.csv"),
                       ("Excel Files", "*.xls *.xlsx")]
        )
        if file_path:
            self.selected_file_path = file_path
            self.lbl_file_path.configure(text=os.path.basename(file_path))

    def submit_query(self):
        if not self.selected_file_path:
            messagebox.showwarning("Warning", "Please select a file first.")
            return
            
        query = self.entry_query.get().strip()
        if not query:
            messagebox.showwarning("Warning", "Please enter a query.")
            return

        self.output_textbox.configure(state="normal")
        self.output_textbox.delete("1.0", "end")
        self.output_textbox.insert("end", "Processing...\n")
        self.output_textbox.configure(state="disabled")
        self.update()

        try:
            result_dict = process_document(self.selected_file_path, query)
            
            output_text = f"--- Document Intelligence Result ---\n\n"
            output_text += f"File Type:       {result_dict['File Type']}\n"
            output_text += f"Original Query:  {result_dict['Original Query']}\n"
            output_text += f"Corrected Query: {result_dict['Corrected Query']}\n"
            output_text += f"Detected Intent: {result_dict['Detected Intent']}\n"
            output_text += f"-" * 40 + "\n\n"
            output_text += f"Result:\n{result_dict['Result']}\n"
            
            self.output_textbox.configure(state="normal")
            self.output_textbox.delete("1.0", "end")
            self.output_textbox.insert("end", output_text)
            self.output_textbox.configure(state="disabled")
            
        except Exception as e:
            self.output_textbox.configure(state="normal")
            self.output_textbox.delete("1.0", "end")
            self.output_textbox.insert("end", f"An error occurred:\n{str(e)}")
            self.output_textbox.configure(state="disabled")

if __name__ == "__main__":
    app = DocumentIntelligenceApp()
    app.mainloop()