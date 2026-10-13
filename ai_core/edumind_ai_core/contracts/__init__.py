"""AI-owned schemas; import concrete models from their defining submodules.

Keep package initialization lightweight so config and document schemas can
share primitive validation rules without circular imports.
"""
