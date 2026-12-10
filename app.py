import os
from datetime import date
from pathlib import Path

import requests
import streamlit as st
from dotenv import load_dotenv

API_URL = "https://kinopoiskapiunofficial.tech/api/v2.2"
ANY_COUNTRY = "Любая страна"
COUNTRIES = (
    ANY_COUNTRY, "Россия", "США", "Великобритания", "Франция",
    "Германия", "Италия", "Испания", "Япония", "Южная Корея",
    "Китай", "Индия", "Канада", "Австралия",
)
COMPANIES = ["Один / одна", "Вдвоём", "С семьёй", "С друзьями"]
MOODS = {
    "Хочу посмеяться": "комедия",
    "Хочу страшное": "ужасы",
    "Хочу романтику": "мелодрама",
    "Хочу приключения": "приключения",
    "Хочу подумать": "драма",
    "Хочу детектив": "детектив",
}


@st.cache_data(ttl=3600, show_spinner=False)
def get_json(endpoint, params=None):
    load_dotenv(Path(__file__).with_name(".env"))
    key = os.getenv("KINOPOISK_API_KEY", "").strip()
    if not key:
        raise ValueError("Добавь KINOPOISK_API_KEY в файл .env.")

    response = requests.get(
        f"{API_URL}/{endpoint}",
        headers={"X-API-KEY": key, "Accept": "application/json"},
        params=params,
        timeout=10,
    )
    response.raise_for_status()
    return response.json()


def get_movies(
    mood, company, min_rating, year_from, max_minutes, country, movie_count,
):
    genre = "семейный" if company == "С семьёй" else MOODS[mood]
    filters = get_json("films/filters")
    genres = filters["genres"]
    genre_ids = {item["genre"].strip().lower(): item["id"] for item in genres}
    if genre not in genre_ids:
        raise ValueError(f"В справочнике API не найден жанр «{genre}».")

    params = {
        "type": "FILM",
        "order": "NUM_VOTE",
        "ratingFrom": min_rating,
        "yearFrom": year_from,
        "page": 1,
    }
    params["genres"] = genre_ids[genre]
    if country != ANY_COUNTRY:
        country_ids = {
            item["country"].strip().casefold(): item["id"]
            for item in filters["countries"]
            if item.get("country")
        }
        api_name = "Корея Южная" if country == "Южная Корея" else country
        country_id = country_ids.get(country.casefold())
        if country_id is None:
            country_id = country_ids.get(api_name.casefold())
        if country_id is None:
            raise ValueError(f"В справочнике API не найдена страна «{country}».")
        params["countries"] = country_id

    raw = get_json("films", params)
    selected = []

    for item in raw["items"]:
        rating = item.get("ratingKinopoisk")
        if rating is None or rating < min_rating:
            continue

        film = get_json(f"films/{item['kinopoiskId']}")
        minutes = film.get("filmLength")
        if max_minutes is not None and (not minutes or minutes > max_minutes):
            continue

        selected.append(film)
        if len(selected) == movie_count:
            break

    return selected, raw, params, genre


def show_movie(film):
    title = film.get("nameRu") or film.get("nameOriginal") or "Без названия"
    poster = film.get("posterUrlPreview") or film.get("posterUrl")
    if poster:
        st.image(poster, width=220)

    st.subheader(title)
    rating = film.get("ratingKinopoisk")
    rating_text = f"{rating:.1f}" if rating is not None else "нет оценки"
    year = film.get("year") or "год неизвестен"
    st.write(f"⭐ {rating_text} · {year}")

    if film.get("filmLength"):
        st.caption(f"Длительность · {film['filmLength']} мин.")
    if film.get("ratingKinopoiskVoteCount") is not None:
        st.caption(f"Голосов · {film['ratingKinopoiskVoteCount']}")

    st.write(
        film.get("shortDescription")
        or film.get("description")
        or "Описание отсутствует."
    )

    if film.get("webUrl"):
        st.link_button("Открыть на Кинопоиске", film["webUrl"])
    elif film.get("kinopoiskId"):
        st.link_button(
            "Открыть на Кинопоиске",
            f"https://www.kinopoisk.ru/film/{film['kinopoiskId']}/",
        )


st.set_page_config(page_title="MovieMatch", page_icon="🎬", layout="wide")
st.title("🎬 MovieMatch")
st.write("Подбор фильмов по настроению, компании и времени на просмотр.")

with st.form("filters"):
    left, right = st.columns(2)
    with left:
        mood = st.selectbox("Настроение", list(MOODS))
        company = st.radio(
            "С кем смотрим?",
            COMPANIES,
        )
        country = st.selectbox("Страна производства", COUNTRIES)
    with right:
        movie_count = st.slider("Сколько фильмов показать?", 1, 9, 3)
        min_rating = st.slider("Минимальный рейтинг", 0.0, 10.0, 7.0, 0.1)
        year_from = st.number_input("Год выпуска от", 1900, date.today().year, 2010)
        runtime = st.selectbox(
            "Максимальная длительность",
            ["Без ограничения", "90 минут", "120 минут", "150 минут"],
        )
    submitted = st.form_submit_button("Подобрать фильмы", type="primary")

if submitted:
    try:
        max_minutes = None if runtime == "Без ограничения" else int(runtime.split()[0])
        with st.spinner("Запрашиваем фильмы у Кинопоиска…"):
            movies, raw, params, genre = get_movies(
                mood, company, min_rating, year_from, max_minutes, country, movie_count
            )
    except requests.HTTPError as error:
        status = error.response.status_code
        messages = {
            401: "Проверь API-ключ в файле .env.",
            402: "Проверь доступную квоту запросов в личном кабинете.",
            429: "Слишком много запросов. Повтори попытку позже.",
        }
        st.error(f"HTTP {status}. {messages.get(status, 'Ошибка API.')}")
    except requests.exceptions.JSONDecodeError:
        st.error("API вернул ответ, который не удалось прочитать как JSON.")
    except requests.RequestException:
        st.error("Не удалось подключиться к API. Проверь интернет и повтори запрос.")
    except ValueError as error:
        st.error(str(error))
    except (KeyError, TypeError):
        st.error("API вернул данные в неожиданном формате.")
    else:
        st.caption(f"Жанр подборки · {genre}")
        if not movies:
            st.warning("Фильмы не найдены. Попробуй ослабить фильтры.")
        else:
            st.caption(f"Найдено {len(movies)} из {movie_count} запрошенных")
            for offset in range(0, len(movies), 3):
                row = movies[offset:offset + 3]
                for column, film in zip(st.columns(3), row):
                    with column:
                        show_movie(film)

        with st.expander("Параметры запроса и сырой JSON"):
            st.write("Параметры запроса")
            st.json(params, expanded=False)
            st.write("Ответ со списком кандидатов")
            st.json(raw, expanded=False)
            if movies:
                st.write("Подробный ответ по первому фильму")
                st.json(movies[0], expanded=False)

st.divider()
st.caption("Источник данных · Kinopoisk Unofficial API")