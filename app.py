"""Local entry point and compatibility imports."""
import base64 as base64
import io as io
import openpyxl as openpyxl
from compare import compare as compare, classify as classify
from readers import LIMIT as LIMIT, parse as parse
from report import export as export, safe_field as safe_field
from web import app as app, latest as latest, HOST as HOST, run

if __name__ == "__main__":
    run()
