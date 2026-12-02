import streamlit as st
from db_operations import Database

# session init
if "user_id" not in st.session_state:
    st.session_state.user_id = None
if "page" not in st.session_state:
    st.session_state.page = "Login"  # pages: login, signup, menu
if "selected_show" not in st.session_state:
    st.session_state.selected_show = None

@st.cache_resource
def get_db():
    return Database()

db = get_db()
@st.cache_resource
def init_database():
    from tables import create_tables
    create_tables()
    db.populate_shows_table("shows.csv")
    db.populate_genre_table("genres.csv")
    db.populate_showgenre_table("show_genres.csv")
    return True

# helpers
def show_watchlist(user_id):
    # display watchlist with status change and rating inputs
    shows = db.get_watchlist_details(user_id)
    if not shows:
        st.info("Your watchlist is empty")
        return

    for show in shows:
        st.write(f"**{show['Title']} ({show['Year']}) - {show['Eps']} eps - [{show['Status']}] {show['Rating']}**")
        st.write(f"genres: {show['Genres']}")
        col1, col2 = st.columns(2)
        with col1:
            # status change
            new_status = st.selectbox(f"change status for {show['Title']}", ["Plan to Watch", "Watched", "Like"], key=f"status_{show['ShowID']}")
            if st.button("update status", key=f"update_{show['ShowID']}"):
                db.change_show_status_frontend(user_id, show['Title'], new_status)
                st.success(f"status updated to {new_status}")
        with col2:
            # rating input
            rating_val = st.number_input(f"rate {show['Title']}", min_value=1.0, max_value=5.0, step=0.5, key=f"rating_{show['ShowID']}")
            if st.button("submit rating", key=f"rate_{show['ShowID']}"):
                db.rate_show_frontend(user_id, show['Title'], rating_val)
                st.success(f"rated {show['Title']} {rating_val}")

def show_card(show_id, title, year, eps, avg, desc):
    genres = db.get_genres_for_show(show_id)
    rating = f"{round(float(avg), 1)}" if avg is not None else "No ratings yet"
    st.write(f"**{title} ({year})** - {eps} eps - Rating: {rating}")
    if desc:
        st.write(desc)
    st.write(f"Genres: {genres}")
    st.divider()

def browse_all_shows():
    shows = db.get_all_shows()
    for show_id, title, year, eps, avg, desc in shows:
        show_card(show_id, title, year, eps, avg, desc)

def browse_by_genre():
    genres = db.get_all_genres()
    genre = st.selectbox("Select genre", genres)
    shows = db.get_shows_by_genre(genre)
    st.write(f"### shows in genre: {genre}")
    for show_id, title, year, eps, avg, desc in shows:
        show_card(show_id, title, year, eps, avg, desc)

def search_shows():
    query = st.text_input("Search shows by title")
    if query:
        results = db.search_show_by_title(query)
        if not results:
            st.info("No matching shows found")
        else:
            st.write(f"### search results for '{query}':")
            for show_id, title, year, eps, avg, desc in results:
                show_card(show_id, title, year, eps, avg, desc)

def add_to_watchlist(user_id):
    # add show to watchlist
    title = st.text_input("Enter title to add to watchlist")
    if st.button("Add show"):
        db.add_show_to_watchlist(user_id, title)
        st.success(f"Added {title} to watchlist")

def remove_from_watchlist(user_id):
    # remove show from watchlist
    title = st.text_input("Enter title to remove from watchlist")
    if st.button("Remove show"):
        db.remove_show_from_watchlist(user_id, title)
        st.success(f"Removed {title} from watchlist")

def logout():
    st.session_state.user_id = None
    st.session_state.page = "Login"
    st.rerun()

# login page
def login():
    st.title("Showboxd Login")
    if "flash" in st.session_state:
        st.success(st.session_state.pop("flash"))

    username = st.text_input("Username").strip()
    password = st.text_input("Password", type="password")
    if st.button("Login"):
        user_id = db.verify_login(username, password)
        if user_id:
            st.session_state.user_id = user_id
            st.session_state.page = "Menu"
            st.rerun()
        else:
            st.error("Incorrect username or password")

    if st.button("Go to sign up"):
        st.session_state.page = "Signup"
        st.rerun()

# signup page
def signup():
    st.title("Create account")
    name = st.text_input("Full name:").strip()
    username = st.text_input("Username:").strip()
    email = st.text_input("Email:").strip()
    password = st.text_input("Password:", type="password")
    if st.button("Sign up"):
        if not (name and username and email and password):
            st.error("please fill in every field")
        elif db.create_user(username, name, email, password):
            st.session_state.flash = f"Account created! Please log in {username}."
            st.session_state.page = "Login"
            st.rerun()
        else:
            st.error("Username or email already in use")

    if st.button("Go to login"):
        st.session_state.page = "Login"
        st.rerun()

# main menu sidebar
def main_menu():
    page = st.sidebar.radio("Navigation", ["Search Shows", "Profile", "Logout"])

    # leaving a page closes any open show
    if st.session_state.get("last_menu") != page:
        st.session_state.selected_show = None
        st.session_state.last_menu = page

    if page == "Search Shows":
        search_page()
    elif page == "Profile":
        profile_page()
    elif page == "Logout":
        logout()

def apply_style():
    st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Poppins:wght@400;600;700&display=swap');
    html, body, .stApp, h1, h2, h3, p, label { font-family: 'Poppins', sans-serif; }
    h1, h2, h3 { font-weight: 700; }
    .stApp { background: linear-gradient(135deg, #141e30 0%, #243b55 100%); }
    .stButton > button { background-color: #0e1117; border: 1px solid #3a3f4b; }
    </style>
    """, unsafe_allow_html=True)

def show_detail(user_id):
    show = db.get_show(st.session_state.selected_show)
    if not show:
        return
    show_id, title, year, eps, avg, desc = show

    if "detail_msg" in st.session_state:
        st.success(st.session_state.pop("detail_msg"))

    avg_text = f"{float(avg):.1f} / 5" if avg is not None else "No ratings yet"
    st.title(title)
    st.write(f"Average Rating: {avg_text}")
    st.write(f"Description: {desc or 'No description available.'}")
    st.write(f"Genres: {db.get_genres_for_show(show_id)}")

    my_rating = db.get_user_rating(user_id, show_id)
    rating = st.slider("Your Rating", 1.0, 5.0, my_rating if my_rating else 3.0, 0.5,
                       key=f"slider_{show_id}")
    if st.button("Submit Rating", key=f"submit_{show_id}"):
        db.rate_show_frontend(user_id, title, rating)
        st.session_state.detail_msg = f"You rated {title} {rating:.1f}."
        st.rerun()
    if st.button("Add to Watchlist", key=f"addwl_{show_id}"):
        db.add_show_to_watchlist(user_id, title)
        st.session_state.detail_msg = f"Added {title} to your watchlist."
        st.rerun()


def search_page():
    user_id = st.session_state.user_id
    st.title("Search for a Show")
    text = st.text_input("Search by title...", key="search_text")
    if st.button("Search"):
        st.session_state.search_query = text.strip()
        st.session_state.selected_show = None

    query = st.session_state.get("search_query", "")
    if query:
        results = db.search_show_by_title(query)
        st.header("Results:")
        if not results:
            st.info("No matching shows found")
        for show_id, title, *_ in results:
            if st.button(title, key=f"result_{show_id}"):
                st.session_state.selected_show = show_id

    if st.session_state.selected_show:
        show_detail(user_id)

def profile_page():
    user_id = st.session_state.user_id
    st.title(f"{db.get_username(user_id)}'s Profile")

    st.header("Watchlist")
    st.divider()
    shows = db.get_watchlist_details(user_id)
    if not shows:
        st.info("Your watchlist is empty")
    for show in shows:
        col1, col2 = st.columns([5, 1])
        with col1:
            with st.container(border=True):
                st.markdown(f"**{show['Title']}**")
                st.write(f"Status: {show['Status']}")
        if col2.button("Remove", key=f"rm_{show['ShowID']}"):
            db.remove_show_from_watchlist(user_id, show['Title'])
            st.rerun()

    st.header("Your Ratings")
    st.divider()
    ratings = db.get_user_ratings(user_id)
    if not ratings:
        st.info("You haven't rated any shows yet")
    for title, value in ratings:
        with st.container(border=True):
            st.markdown(f"**{title}** — Rating: {float(value):.1f} / 5")

# main runner
def main():
    # init tables once per app start
    apply_style()
    init_database()

    # route to page
    if st.session_state.page == "Login":
        login()
    elif st.session_state.page == "Signup":
        signup()
    elif st.session_state.page == "Menu":
        main_menu()

if __name__ == "__main__":
    main()

