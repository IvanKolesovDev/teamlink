from datetime import datetime
from sqlalchemy import String, Integer, Text, ForeignKey, DateTime, UniqueConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from database import Base


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(64), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    avatar_url: Mapped[str] = mapped_column(String(255), default="/static/avatars/default.png")
    bio: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    ratings_received: Mapped[list["Rating"]] = relationship(
        foreign_keys="Rating.target_id", back_populates="target"
    )
    ratings_given: Mapped[list["Rating"]] = relationship(
        foreign_keys="Rating.author_id", back_populates="author"
    )


class Game(Base):
    __tablename__ = "games"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(64))


class Rating(Base):
    __tablename__ = "ratings"
    id: Mapped[int] = mapped_column(primary_key=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    target_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    score: Mapped[int] = mapped_column(Integer)
    review_text: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    author: Mapped["User"] = relationship(foreign_keys=[author_id], back_populates="ratings_given")
    target: Mapped["User"] = relationship(foreign_keys=[target_id], back_populates="ratings_received")

    __table_args__ = (UniqueConstraint("author_id", "target_id", name="uq_author_target"),)


class GameChatMessage(Base):
    __tablename__ = "game_chat_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class DirectMessage(Base):
    __tablename__ = "direct_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    receiver_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    text: Mapped[str] = mapped_column(Text)
    is_read: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    __table_args__ = (Index("ix_dm_pair", "sender_id", "receiver_id"),)

class Lobby(Base):
    __tablename__ = "lobbies"
    id: Mapped[int] = mapped_column(primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id"), index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))

    # Режим поиска: 'players' (игроки), 'team' (команда), 'teammate' (тиммейт)
    mode: Mapped[str] = mapped_column(String(32))
    description: Mapped[str] = mapped_column(Text, default="")
    max_slots: Mapped[int] = mapped_column(Integer, default=5)

    # True - поиск идет, лобби видно в списке. False - лобби закрыто/игра началась
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    # Связи (каскадное удаление: удаляем лобби -> удаляются его участники и чат)
    owner: Mapped["User"] = relationship(foreign_keys=[owner_id])
    members: Mapped[list["LobbyMember"]] = relationship(back_populates="lobby", cascade="all, delete-orphan")
    messages: Mapped[list["LobbyMessage"]] = relationship(back_populates="lobby", cascade="all, delete-orphan")


class LobbyMember(Base):
    __tablename__ = "lobby_members"
    id: Mapped[int] = mapped_column(primary_key=True)
    lobby_id: Mapped[int] = mapped_column(ForeignKey("lobbies.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    joined_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    lobby: Mapped["Lobby"] = relationship(back_populates="members")
    user: Mapped["User"] = relationship(foreign_keys=[user_id])

    # Запрещаем одному юзеру вступать в одно лобби дважды
    __table_args__ = (UniqueConstraint("lobby_id", "user_id", name="uq_lobby_user"),)


class LobbyMessage(Base):
    __tablename__ = "lobby_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    lobby_id: Mapped[int] = mapped_column(ForeignKey("lobbies.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    lobby: Mapped["Lobby"] = relationship(back_populates="messages")
    author: Mapped["User"] = relationship(foreign_keys=[author_id])