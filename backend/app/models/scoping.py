"""Use one identity map per data source. The API cannot choose a source from user input."""

from sqlalchemy import event, inspect
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria

from backend.app.models import Post, Source


class SourceSession(Session):
    def __init__(self, *args, post_source: Source, **kwargs):
        super().__init__(*args, **kwargs)
        self.post_source = Source(post_source)


def scoped_session(engine: AsyncEngine, source: Source) -> AsyncSession:
    return AsyncSession(
        engine, sync_session_class=SourceSession, post_source=source, expire_on_commit=False
    )


@event.listens_for(SourceSession, "do_orm_execute")
def scope_posts(state: ORMExecuteState) -> None:
    if state.is_select:
        source = state.session.post_source
        state.statement = state.statement.options(
            with_loader_criteria(
                Post, lambda post: post.data_source_type == source, include_aliases=True
            )
        )
    elif state.bind_mapper and state.bind_mapper.class_ is Post:
        raise ValueError("Bulk post changes bypass source validation")


@event.listens_for(SourceSession, "before_flush")
def check_changes(session: SourceSession, flush_context, instances) -> None:
    for row in session.new | session.dirty | session.deleted:
        if not isinstance(row, Post):
            continue
        if row.data_source_type != session.post_source:
            raise ValueError("Post does not belong to this data source")
        if row not in session.new and inspect(row).attrs.data_source_type.history.has_changes():
            raise ValueError("Post source cannot be changed")
