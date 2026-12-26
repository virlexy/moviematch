import os
from datetime import date
from pathlib import Path

import requests
import streamlit as st
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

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
TEMPORARY_STATUSES = (500, 502, 503, 504)
# Snapshot for the demo when Kinopoisk is unavailable. Each ID links to its source.
DEMO_FILMS = (
    (535341, "1+1", 2011, 112, 8.9, ("Франция",), ("комедия", "драма")),
    (906042, "Приключения Паддингтона 2", 2017, 103, 8.3,
     ("Великобритания", "Франция"), ("семейный", "приключения", "комедия")),
    (1188529, "Достать ножи", 2019, 130, 8.2, ("США",), ("детектив", "комедия")),
    (841081, "Ла-Ла Ленд", 2016, 128, 8.1, ("США",),
     ("мелодрама", "драма", "комедия")),
    (1044906, "Тихое место", 2018, 90, 6.8, ("США",), ("ужасы",)),
    (5457899, "Дикий робот", 2024, 102, 8.3, ("США", "Япония"),
     ("семейный", "приключения")),
    (1395801, "Лука", 2021, 95, 7.8, ("США",), ("семейный", "приключения")),
    (775278, "Энканто", 2021, 102, 7.5, ("США",), ("семейный", "комедия")),
    (4370148, "Чебурашка", 2022, 113, 7.7, ("Россия",), ("семейный", "комедия")),
)


def demo_movies(genre, min_rating, year_from, max_minutes, country, movie_count):
    candidates = []
    for film_id, title, year, minutes, rating, countries, genres in DEMO_FILMS:
        if genre not in genres:
            continue
        differences = []
        if country != ANY_COUNTRY and country not in countries:
            differences.append("страна — " + ", ".join(countries))
        if year < year_from:
            differences.append(f"выпущен раньше {year_from} года")
        if rating < min_rating:
            differences.append(f"рейтинг ниже {min_rating:g}")
        if max_minutes is not None and minutes > max_minutes:
            differences.append(f"дольше лимита на {minutes - max_minutes} мин.")
        candidates.append({
            "kinopoiskId": film_id, "nameRu": title, "year": year,
            "filmLength": minutes, "ratingKinopoisk": rating,
            "demoDifferences": differences,
        })

    exact = [film for film in candidates if not film["demoDifferences"]]
    if exact:
        return exact[:movie_count]
    return sorted(candidates, key=lambda film: (
        len(film["demoDifferences"]),
        max(0, film["filmLength"] - max_minutes) if max_minutes is not None else 0,
        -film["ratingKinopoisk"],
    ))[:movie_count]


@st.cache_data(ttl=3600, show_spinner=False)
def get_json(endpoint, params=None):
    load_dotenv(Path(__file__).with_name(".env"))
    key = os.getenv("KINOPOISK_API_KEY", "").strip()
    if not key:
        raise ValueError("API-ключ не настроен. Добавь KINOPOISK_API_KEY в Secrets на Streamlit или в локальный .env.")

    retries = Retry(
        total=2, allowed_methods={"GET"}, status_forcelist=TEMPORARY_STATUSES,
        backoff_factor=0.5, respect_retry_after_header=False, raise_on_status=False,
    )
    with requests.Session() as session:
        session.mount("https://", HTTPAdapter(max_retries=retries))
        response = session.get(
            f"{API_URL}/{endpoint}",
            headers={"X-API-KEY": key, "Accept": "application/json"},
            params=params,
            timeout=(3, 5),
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
    if film.get("demoDifferences"):
        st.caption("Отличия от запроса · " + " · ".join(film["demoDifferences"]))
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
    max_minutes = None if runtime == "Без ограничения" else int(runtime.split()[0])
    query = (mood, company, min_rating, year_from, max_minutes, country, movie_count)
    genre = "семейный" if company == "С семьёй" else MOODS[mood]
    movies = raw = params = None
    outage = False
    approximate_demo = False
    try:
        with st.spinner("Запрашиваем фильмы у Кинопоиска…"):
            movies, raw, params, genre = get_movies(*query)
        st.session_state["last_live_result"] = (query, movies, raw, params)
    except requests.HTTPError as error:
        status = error.response.status_code
        messages = {
            401: "Проверь API-ключ в Secrets на Streamlit или в локальном .env.",
            402: "Проверь доступную квоту запросов в личном кабинете.",
            429: "Слишком много запросов. Повтори попытку позже.",
        }
        if status in TEMPORARY_STATUSES:
            outage = True
        else:
            st.error(f"HTTP {status}. {messages.get(status, 'Ошибка API.')}")
    except requests.exceptions.JSONDecodeError:
        st.error("API вернул ответ, который не удалось прочитать как JSON.")
    except (requests.ConnectionError, requests.Timeout):
        outage = True
    except requests.RequestException:
        st.error("Не удалось подключиться к API. Проверь интернет и повтори запрос.")
    except ValueError as error:
        st.error(str(error))
    except (KeyError, TypeError):
        st.error("API вернул данные в неожиданном формате.")

    if outage:
        previous = st.session_state.get("last_live_result")
        if previous is not None and previous[0] == query:
            _, movies, raw, params = previous
            st.warning("Кинопоиск временно недоступен. Показываем предыдущую подборку с этими фильтрами.")
        else:
            movies = demo_movies(genre, min_rating, year_from, max_minutes, country, movie_count)
            approximate_demo = bool(movies and movies[0]["demoDifferences"])
            st.warning("Кинопоиск временно недоступен. Используем небольшой демо-каталог с сохранёнными рейтингами.")

    if movies is not None:
        st.caption(f"Жанр подборки · {genre}")
        if not movies:
            if outage and raw is None:
                st.info("В демо-каталоге нет фильмов с такими фильтрами. Измени фильтры или повтори запрос позже.")
            else:
                st.warning("Фильмы не найдены. Попробуй ослабить фильтры.")
        else:
            if approximate_demo:
                st.info("Точных совпадений в демо-каталоге нет. Ниже ближайшие варианты того же жанра с отмеченными отличиями.")
            else:
                label = "В демо-каталоге найдено" if outage and raw is None else "Найдено"
                st.caption(f"{label} {len(movies)} из {movie_count} запрошенных")
            for offset in range(0, len(movies), 3):
                row = movies[offset:offset + 3]
                for column, film in zip(st.columns(3), row):
                    with column:
                        show_movie(film)

        if raw is not None:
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
