# Python Conventions

- Follow PEP 8 and existing formatter and linter settings.
- Use snake_case for functions and variables, PascalCase for classes.
- Add type hints to function parameters and return values.
- Use Pydantic for external input and output validation.
- Prefer composition and dependency injection over inheritance.
- Use async I/O for concurrent network operations; avoid blocking the event loop.
- Use specific exceptions; do not silently swallow errors.
- Keep configuration separate from business logic.
- Use context managers for resources that require cleanup.
- Write pytest tests and mock external services in unit tests.
