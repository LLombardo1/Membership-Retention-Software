import io

from backend import csv_import, csv_reader


def upload(*files, user="staff"):
    prepared = [csv_reader.prepare_file(name, io.StringIO(text)) for name, text in files]
    return csv_import.import_files(prepared, user)