from app.db.session import SessionLocal
from app.models.book import Book, BookCopy
from app.models.tag import Tag


def seed_database():
    db = SessionLocal()

    try:
        if db.query(Book).count() > 0:
            print("Books already exist.")
            return

        book1 = Book(
			id=120,
			title="Clean Code",
			author="Robert C. Martin",
			genre="Software Engineering",
			publication_year=2008,
			description=(
				"A practical guide to writing clean, readable, "
				"and maintainable software."
			)
		)

        book2 = Book(
			id=121,
			title="Design Patterns",
			author="Erich Gamma et al.",
			genre="Software Engineering",
			publication_year=1994,
			description=(
				"Introduces reusable object-oriented design patterns "
				"for solving common software design problems."
			)
		)

        book3 = Book(
			id=122,
			title="Introduction to Algorithms",
			author="Cormen et al.",
			genre="Computer Science",
			publication_year=2022,
			description=(
				"A comprehensive introduction to algorithms, "
				"data structures, and algorithm analysis."
			)
		)

        beginner_friendly = Tag(
            name="beginner-friendly"
        )

        practical = Tag(
            name="practical"
        )

        best_practices = Tag(
            name="best-practices"
        )

        readability = Tag(
            name="readability"
        )

        maintainability = Tag(
            name="maintainability"
        )

        object_oriented = Tag(
            name="object-oriented"
        )

        design_patterns = Tag(
            name="design-patterns"
        )

        algorithms = Tag(
            name="algorithms"
        )

        data_structures = Tag(
            name="data-structures"
        )

        advanced = Tag(
            name="advanced"
        )

        book1.tags = [
            beginner_friendly,
            practical,
            best_practices,
            readability,
            maintainability,
            object_oriented
        ]

        book2.tags = [
            practical,
            object_oriented,
            design_patterns,
            advanced
        ]

        book3.tags = [
            algorithms,
            data_structures,
            advanced
        ]

        db.add_all([
            book1,
            book2,
            book3,
            beginner_friendly,
            practical,
            best_practices,
            readability,
            maintainability,
            object_oriented,
            design_patterns,
            algorithms,
            data_structures,
            advanced
        ])

        db.flush()

        copies = [
            BookCopy(
                id="120-001",
                book_id=120,
                status="available"
            ),
            BookCopy(
                id="120-002",
                book_id=120,
                status="available"
            ),
            BookCopy(
                id="121-001",
                book_id=121,
                status="available"
            ),
            BookCopy(
                id="122-001",
                book_id=122,
                status="available"
            ),
            BookCopy(
                id="122-002",
                book_id=122,
                status="available"
            ),
            BookCopy(
                id="122-003",
                book_id=122,
                status="available"
            )
        ]

        db.add_all(copies)

        db.commit()

        print("Sample books added.")

    finally:
        db.close()


if __name__ == "__main__":
    seed_database()