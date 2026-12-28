from django.contrib.staticfiles.storage import ManifestStaticFilesStorage


class StaticStorage(ManifestStaticFilesStorage):
    """Put a hash of the content in each file name, so that browsers never keep an old version."""

    # Without this, a script would import the others under their plain names.
    support_js_module_import_aggregation = True
