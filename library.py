"""Menu-driven community library reservation system."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
import shlex
from typing import Iterable


BOOKS_FILE = Path(__file__).with_name("books.txt")
EMAIL_PATTERN = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+"
    r"@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$"
)


@dataclass
class Book:
    """One book record stored in the library catalog."""

    book_id: str
    title: str
    author: str
    genre: str
    status: str = "Available"
    reserved_by: str | None = None

    @classmethod
    def from_line(cls, line: str) -> "Book":
        """Parse one quoted record from books.txt."""
        values = shlex.split(line, comments=False, posix=True)

        if len(values) not in (5, 6):
            raise ValueError("Expected five or six fields.")

        book_id, title, author, genre, status = values[:5]
        normalized_status = status.capitalize()

        if not book_id.isdigit():
            raise ValueError("Book ID must contain digits only.")

        if normalized_status not in {"Available", "Reserved"}:
            raise ValueError("Status must be Available or Reserved.")

        reserved_by = values[5] if len(values) == 6 else None

        if normalized_status == "Reserved" and not reserved_by:
            raise ValueError("Reserved books require an email address.")

        if normalized_status == "Available":
            reserved_by = None

        return cls(
            book_id=book_id,
            title=title,
            author=author,
            genre=genre,
            status=normalized_status,
            reserved_by=reserved_by,
        )

    def to_line(self) -> str:
        """Serialize the record in the original readable text format."""
        line = (
            f"{self.book_id} "
            f"{json.dumps(self.title, ensure_ascii=False)} "
            f"{json.dumps(self.author, ensure_ascii=False)} "
            f"{self.genre} {self.status}"
        )

        if self.status == "Reserved" and self.reserved_by:
            line += f" {self.reserved_by}"

        return line


class Library:
    """Load, query, and update the book catalog."""

    def __init__(self, books_file: Path = BOOKS_FILE):
        self.books_file = Path(books_file)
        self.books = self.load_books()

    def load_books(self) -> list[Book]:
        """Load valid records while reporting malformed lines."""
        self.books_file.touch(exist_ok=True)
        books: list[Book] = []
        seen_ids: set[str] = set()

        with self.books_file.open("r", encoding="utf-8") as file:
            for line_number, raw_line in enumerate(file, start=1):
                line = raw_line.strip()

                if not line:
                    continue

                try:
                    book = Book.from_line(line)
                except ValueError as error:
                    print(
                        f"Skipping invalid record on line {line_number}: "
                        f"{error}"
                    )
                    continue

                if book.book_id in seen_ids:
                    print(
                        f"Skipping duplicate book ID {book.book_id} "
                        f"on line {line_number}."
                    )
                    continue

                seen_ids.add(book.book_id)
                books.append(book)

        return books

    def save_books(self) -> None:
        """Save catalog changes atomically."""
        temporary_file = self.books_file.with_suffix(".tmp")

        with temporary_file.open("w", encoding="utf-8") as file:
            for book in sorted(
                self.books,
                key=lambda item: int(item.book_id),
            ):
                file.write(book.to_line() + "\n")

        temporary_file.replace(self.books_file)

    def find_book(self, book_id: str) -> Book | None:
        """Find a book by its identifier."""
        return next(
            (
                book
                for book in self.books
                if book.book_id == book_id
            ),
            None,
        )

    def reserve_book(self, book_id: str, email: str) -> tuple[bool, str]:
        """Reserve an available book for one email address."""
        book = self.find_book(book_id)

        if book is None:
            return False, "Book not found."

        if book.status == "Reserved":
            return (
                False,
                f'"{book.title}" is already reserved.',
            )

        book.status = "Reserved"
        book.reserved_by = email
        self.save_books()

        return True, f'"{book.title}" was reserved successfully.'

    def cancel_reservation(
        self,
        book_id: str,
        email: str,
    ) -> tuple[bool, str]:
        """Cancel a reservation only for the matching email address."""
        book = self.find_book(book_id)

        if book is None:
            return False, "Book not found."

        if book.status != "Reserved":
            return False, f'"{book.title}" is not reserved.'

        if book.reserved_by.casefold() != email.casefold():
            return False, "This reservation belongs to another email."

        book.status = "Available"
        book.reserved_by = None
        self.save_books()

        return True, f'Reservation for "{book.title}" was canceled.'

    def reservations_for(self, email: str) -> list[Book]:
        """Return all books reserved by one email address."""
        return [
            book
            for book in self.books
            if (
                book.status == "Reserved"
                and book.reserved_by
                and book.reserved_by.casefold() == email.casefold()
            )
        ]


def is_valid_email(email: str) -> bool:
    """Validate a practical email-address format."""
    return bool(EMAIL_PATTERN.fullmatch(email.strip()))


def print_books(books: Iterable[Book]) -> None:
    """Display books as a compact terminal table."""
    records = list(books)

    if not records:
        print("No books found.")
        return

    header = (
        f'{"ID":<6}'
        f'{"Title":<34}'
        f'{"Author":<26}'
        f'{"Genre":<16}'
        f'{"Status":<22}'
    )

    print(header)
    print("-" * len(header))

    for book in records:
        status = book.status

        if book.status == "Reserved" and book.reserved_by:
            status = f"Reserved: {book.reserved_by}"

        print(
            f"{book.book_id:<6}"
            f"{book.title[:32]:<34}"
            f"{book.author[:24]:<26}"
            f"{book.genre[:14]:<16}"
            f"{status[:20]:<22}"
        )


def prompt_email() -> str | None:
    """Read and validate an email address."""
    email = input("Email: ").strip()

    if not is_valid_email(email):
        print("Enter a valid email address.")
        return None

    return email


def view_catalog(library: Library) -> None:
    """Display the complete catalog."""
    print_books(library.books)


def reserve_book(library: Library) -> None:
    """Handle one reservation request."""
    book_id = input("Book ID: ").strip()
    email = prompt_email()

    if email is None:
        return

    _, message = library.reserve_book(book_id, email)
    print(message)


def cancel_reservation(library: Library) -> None:
    """Handle one cancellation request."""
    book_id = input("Book ID: ").strip()
    email = prompt_email()

    if email is None:
        return

    _, message = library.cancel_reservation(book_id, email)
    print(message)


def view_reservations(library: Library) -> None:
    """Display reservations belonging to one email address."""
    email = prompt_email()

    if email is None:
        return

    print_books(library.reservations_for(email))


def main() -> None:
    """Run the interactive library menu."""
    library = Library()

    actions = {
        "1": view_catalog,
        "2": reserve_book,
        "3": cancel_reservation,
        "4": view_reservations,
    }

    while True:
        print(
            "\nCommunity Library Reservation System\n"
            "1. View books\n"
            "2. Reserve a book\n"
            "3. Cancel a reservation\n"
            "4. View my reservations\n"
            "5. Exit"
        )

        choice = input("Choose an option: ").strip()

        if choice == "5":
            print("Goodbye.")
            break

        action = actions.get(choice)

        if action is None:
            print("Choose a number from 1 to 5.")
        else:
            action(library)


if __name__ == "__main__":
    main()
