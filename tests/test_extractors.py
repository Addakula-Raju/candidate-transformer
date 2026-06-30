from pathlib import Path

import pytest

from src.extractors.csv_extractor import CSVExtractor
from src.extractors.pdf_extractor import PDFExtractor
from src.models.candidate import SourceType


class TestCSVExtractor:
    def test_missing_file_returns_empty_with_warning(self) -> None:
        result = CSVExtractor().extract("/nonexistent/path/recruiter.csv")
        assert result.source == SourceType.RECRUITER_CSV
        assert result.full_name is None
        assert any("not found" in w.lower() for w in result.extraction_warnings)

    def test_none_path_returns_empty_with_warning(self) -> None:
        result = CSVExtractor().extract(None)
        assert result.full_name is None
        assert result.extraction_warnings

    def test_empty_file_returns_empty_with_warning(self, tmp_path: Path) -> None:
        csv_path = tmp_path / "empty.csv"
        csv_path.write_text("")
        result = CSVExtractor().extract(str(csv_path))
        assert result.full_name is None
        assert any("empty" in w.lower() for w in result.extraction_warnings)

    def test_valid_row_extracted(self, tmp_path: Path) -> None:
        csv_path = tmp_path / "recruiter.csv"
        csv_path.write_text(
            "name,email,phone,current_company,title\nJane Doe,jane@example.com,9876543210,Acme,Engineer\n"
        )
        result = CSVExtractor().extract(str(csv_path))
        assert result.full_name == "Jane Doe"
        assert result.emails == ["jane@example.com"]
        assert result.phones == ["9876543210"]
        assert result.headline == "Engineer"
        assert result.experience[0].company == "Acme"

    def test_header_aliases_are_recognized(self, tmp_path: Path) -> None:
        csv_path = tmp_path / "recruiter.csv"
        csv_path.write_text("full_name,email_address,mobile\nJane Doe,jane@example.com,9876543210\n")
        result = CSVExtractor().extract(str(csv_path))
        assert result.full_name == "Jane Doe"
        assert result.phones == ["9876543210"]

    def test_unrecognized_header_yields_warning(self, tmp_path: Path) -> None:
        csv_path = tmp_path / "recruiter.csv"
        csv_path.write_text("foo,bar\n1,2\n")
        result = CSVExtractor().extract(str(csv_path))
        assert result.full_name is None
        assert any("did not match" in w.lower() for w in result.extraction_warnings)

    def test_corrupted_binary_file_does_not_crash(self, tmp_path: Path) -> None:
        csv_path = tmp_path / "recruiter.csv"
        csv_path.write_bytes(b"\xff\xfe\x00\x01garbage\x00binary")
        result = CSVExtractor().extract(str(csv_path))
        # Must not raise; either extracts nothing useful or partial data.
        assert isinstance(result.extraction_warnings, list)


class TestPDFExtractor:
    def test_missing_file_returns_empty_with_warning(self) -> None:
        result = PDFExtractor().extract("/nonexistent/path/resume.pdf")
        assert result.source == SourceType.RESUME_PDF
        assert any("not found" in w.lower() for w in result.extraction_warnings)

    def test_none_path_returns_empty_with_warning(self) -> None:
        result = PDFExtractor().extract(None)
        assert result.extraction_warnings

    def test_empty_pdf_file_does_not_crash(self, tmp_path: Path) -> None:
        pdf_path = tmp_path / "empty.pdf"
        pdf_path.write_bytes(b"")
        result = PDFExtractor().extract(str(pdf_path))
        assert result.full_name is None
        assert result.extraction_warnings

    def test_corrupted_pdf_does_not_crash(self, tmp_path: Path) -> None:
        pdf_path = tmp_path / "corrupt.pdf"
        pdf_path.write_text("this is not a real pdf file")
        result = PDFExtractor().extract(str(pdf_path))
        assert result.full_name is None
        assert result.extraction_warnings

    def test_real_sample_resume_extracts_expected_fields(self) -> None:
        sample_path = Path(__file__).parent.parent / "sample_data" / "sample_resume.pdf"
        if not sample_path.exists():
            pytest.skip("sample_resume.pdf fixture not generated")
        result = PDFExtractor().extract(str(sample_path))
        assert result.full_name == "Raju Kumar"
        assert "raju.kumar@example.com" in result.emails
        assert "Python" in [s for s in result.skills]
        assert result.location.city == "Hyderabad"
        assert len(result.experience) == 2
        assert len(result.education) == 1
