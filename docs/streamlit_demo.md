# Streamlit Zoning Context Demo

Install the focused demo dependencies and start the app from the project root:

```powershell
python -m pip install -r requirements_demo.txt
streamlit run streamlit_app.py
```

The app accepts any Jersey City property address. The three sidebar addresses are validation examples only; samples and custom inputs all use the same live ArcGIS World Geocoder and the same six public Jersey City GIS layer queries.

The default demo retrieves address and zoning context only. It does not invoke the LLM-backed Phase 6–10 workflow or fabricate detailed zoning rules. To enable the existing deeper pipeline hook in an environment where official documents, indexes, and structured-output configuration are available:

```powershell
$env:NUIC_DEMO_ENABLE_DEEP_ANALYSIS = "1"
streamlit run streamlit_app.py
```

If that deeper workflow is unavailable or returns no supported report, the live GIS context remains visible and the app explains the next document-analysis step.

## In-memory document Q&A

For a redevelopment plan with a verified public PDF attachment, the app:

1. resolves the GIS source through the local document registry or the official Jersey City dataset metadata;
2. downloads the PDF into memory with size, timeout, and page limits;
3. extracts page-aware text without writing the PDF to disk;
4. provides a readable page-by-page extracted-text preview;
5. retrieves passages relevant to the user's question; and
6. displays supporting PDF page numbers and exact source text.

When `OPENAI_API_KEY` is configured, the app requests a source-grounded narrative answer and validates every returned quotation against the extracted PDF page. If no key is configured, or the model request fails, the app remains usable and shows the most relevant original passages without inferring a conclusion.

```powershell
$env:OPENAI_API_KEY = "your-api-key"
$env:OPENAI_DOCUMENT_QA_MODEL = "gpt-5-mini"  # optional
streamlit run streamlit_app.py
```

Chapter 345 is currently linked through Municode as HTML rather than as a verified PDF. The app reports that limitation instead of treating the HTML page as a PDF. Image-only PDFs are also reported as requiring OCR.

This application is a preliminary acquisition-screening tool, not a final zoning determination, legal opinion, architectural approval, or substitute for official municipal review.
