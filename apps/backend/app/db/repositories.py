from collections.abc import Mapping

from sqlalchemy import Table, insert, select
from sqlalchemy.engine import RowMapping
from sqlalchemy.orm import Session


class TableRepository:
    def __init__(self, session: Session, table: Table) -> None:
        if "id" not in table.c:
            raise ValueError("Repository tables must define an id column.")
        self._session = session
        self._table = table

    def get_by_id(self, entity_id: int) -> RowMapping | None:
        statement = select(self._table).where(self._table.c.id == entity_id)
        return self._session.execute(statement).mappings().one_or_none()

    def add(self, values: Mapping[str, object]) -> RowMapping:
        statement = (
            insert(self._table)
            .values(**dict(values))
            .returning(*self._table.c)
        )
        return self._session.execute(statement).mappings().one()
