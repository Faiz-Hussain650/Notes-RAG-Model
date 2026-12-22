from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import AcceleratorOptions, PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption


def create_pdf_converter():
    """Fast converter for PDFs that already have a text layer.

    OCR, table structure and image rendering are all off. They are the slow
    parts of Docling and typed notes don't need them.
    """
    options = PdfPipelineOptions()
    options.do_ocr = False
    options.do_table_structure = False
    options.force_backend_text = True
    options.generate_page_images = False
    options.generate_picture_images = False
    options.accelerator_options = AcceleratorOptions(num_threads=2, device="cpu")

    return DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
    )


def pdf_to_markdown(converter, pdf_path):
    result = converter.convert(str(pdf_path))
    return result.document.export_to_markdown()
