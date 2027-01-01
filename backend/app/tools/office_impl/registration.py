"""Loaded only when the Office SDK is installed."""

from app.tools.office_impl._office_basic import (
    AddOfficeElementTool,
    CreateOfficeDocumentTool,
    FillOfficeTemplateTool,
    GetOfficeDocumentInfoTool,
    GetOfficeElementTool,
    QueryOfficeElementsTool,
    ReadOfficeDocumentTool,
    RemoveOfficeElementTool,
    SetOfficePropertyTool,
    ValidateOfficeDocumentTool,
)
from app.tools.office_impl._office_excel_scripts import (
    BuildExcelTemplateScriptTool,
    CreateExcelChartTool,
    GetPresentationHtmlTool,
    ReadExcelCellTool,
    SetExcelCellTool,
)
from app.tools.office_impl._office_presentation_script import BuildPresentationScriptTool
from app.tools.office_impl._office_word_scripts import BuildWordTemplateScriptTool

OFFICE_CLASSES = (
    BuildWordTemplateScriptTool,
    BuildExcelTemplateScriptTool,
    BuildPresentationScriptTool,
    CreateOfficeDocumentTool,
    ReadOfficeDocumentTool,
    GetOfficeDocumentInfoTool,
    ValidateOfficeDocumentTool,
    GetOfficeElementTool,
    QueryOfficeElementsTool,
    SetOfficePropertyTool,
    AddOfficeElementTool,
    RemoveOfficeElementTool,
    FillOfficeTemplateTool,
    ReadExcelCellTool,
    SetExcelCellTool,
    CreateExcelChartTool,
    GetPresentationHtmlTool,
)
