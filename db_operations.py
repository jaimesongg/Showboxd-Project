from db_connection import get_connection
from helper import helper
import csv
import bcrypt

class Database:

    def __init__(self):
        # initialize db connection and cursor for queries
        self.conn = get_connection()
        self.cursor = self.conn.cursor(buffered=True)

    # check if a table is empty
    def table_empty(self, table_name):
        self.cursor.execute(f"select count(*) from {table_name}")
        return self.cursor.fetchone()[0] == 0

    # populate shows table from csv
    def populate_shows_table(self, filepath):
        data = helper.data_cleaner(filepath)[1:]  # skip header
        self.cursor.execute("select lower(Title) from Shows")
        existing = {r[0] for r in self.cursor.fetchall()}

        new_rows = []
        for line_no, row in enumerate(data, start=2):  # line 1 is the header
            if len(row) != 4:
                print(f"line {line_no}: skipped, expected 4 columns but got {len(row)}: {row}")
                continue
            title, year, desc, epcount = row
            if title is None:
                print(f"line {line_no}: skipped, empty title")
                continue
            title = str(title).strip()
            if title.lower() in existing:
                continue

            # validate year and episode count
            try:
                year = int(year) if year is not None else None
                epcount = int(epcount) if epcount is not None else None
                if year is not None and not (1901 <= year <= 2155):
                    raise ValueError("year out of range")
            except (ValueError, TypeError):
                print(f"line {line_no}: skipped '{title}', bad year or episode count (year={year!r}, eps={epcount!r})")
                continue

            existing.add(title.lower())
            new_rows.append((title, year, desc, epcount))

        if new_rows:
            self.cursor.executemany(
                "insert into Shows (Title, ReleaseYear, Description, EpCount) values (%s, %s, %s, %s)",
                new_rows
            )
            self.conn.commit()
        print(f"shows table: {len(new_rows)} new shows added.\n")

    def populate_genre_table(self, filepath):
        data = helper.data_cleaner(filepath)[1:]  # skip header
        self.cursor.execute("select lower(Name) from Genre")
        existing = {r[0] for r in self.cursor.fetchall()}

        new_rows = []
        for row in data:
            if len(row) != 1:
                print("skipped invalid genre row:", row)
                continue
            name = row[0].strip()
            if not name or name.lower() in existing:
                continue
            existing.add(name.lower())
            new_rows.append((name,))

        if new_rows:
            self.cursor.executemany("insert into Genre (Name) values (%s)", new_rows)
            self.conn.commit()
        print(f"genre table: {len(new_rows)} new genres added.\n")

    def populate_showgenre_table(self, filepath):
        data = helper.data_cleaner(filepath)[1:]  # skip header

        self.cursor.execute("select lower(Title), ShowID from Shows")
        show_ids = dict(self.cursor.fetchall())
        self.cursor.execute("select lower(Name), GenreID from Genre")
        genre_ids = dict(self.cursor.fetchall())

        pairs = set()
        for row in data:
            if len(row) != 2:
                print("skipped invalid showgenre row:", row)
                continue
            title, genre_name = row[0].strip().lower(), row[1].strip().lower()
            if title not in show_ids:
                print(f"show not found: '{row[0].strip()}'")
                continue
            if genre_name not in genre_ids:
                print(f"genre not found: '{row[1].strip()}'")
                continue
            pairs.add((show_ids[title], genre_ids[genre_name]))

        if pairs:
            self.cursor.executemany(
                "insert ignore into ShowGenre (ShowID, GenreID) values (%s, %s)", list(pairs)
            )
            self.conn.commit()
        print(f"showgenre table: {len(pairs)} show-genre links checked.\n")

    # get comma-separated genres for a show from view
    def get_genres_for_show(self, show_id):
        self.cursor.execute("select Genres from ShowWithGenres where ShowID=%s", (show_id,))
        row = self.cursor.fetchone()
        return row[0] if row else "no genres"

    # get user id from username
    def get_user_id(self, username):
        self.cursor.execute("select UserID from Users where Username=%s", (username,))
        row = self.cursor.fetchone()
        return row[0] if row else None

    # create new user, return False if username exists
    def create_user(self, username, name, email, password):
        if self.get_user_id(username):
            return False
        self.cursor.execute("select UserID from Users where Email=%s", (email,))
        if self.cursor.fetchone():
            return False
        hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
        self.cursor.execute(
            "insert into Users (Name, Username, Email, Password) values (%s, %s, %s, %s)",
            (name, username, email, hashed)
        )
        self.conn.commit()
        return True

    def verify_login(self, username, password):
        self.cursor.execute("select UserID, Password from Users where Username=%s", (username,))
        row = self.cursor.fetchone()
        if not row:
            return None
        user_id, stored = row
        try:
            if bcrypt.checkpw(password.encode("utf-8"), stored.encode("utf-8")):
                return user_id
        except ValueError:
            pass  # stored password isn't a bcrypt hash (an old account)
        return None

    # get all shows for browsing
    def get_all_shows(self):
        self.cursor.execute("select ShowID, Title, ReleaseYear, EpCount, AverageRating, Description from Shows order by Title")
        return self.cursor.fetchall()

    # get all genre names
    def get_all_genres(self):
        self.cursor.execute("select Name from Genre order by Name")
        return [r[0] for r in self.cursor.fetchall()]

    # get shows for a specific genre
    def get_shows_by_genre(self, genre_name):
        query = """
            select Shows.ShowID, Shows.Title, Shows.ReleaseYear, Shows.EpCount, Shows.AverageRating, Shows.Description            from Shows
            join ShowGenre on Shows.ShowID = ShowGenre.ShowID
            join Genre on Genre.GenreID = ShowGenre.GenreID
            where Genre.Name = %s
            order by Shows.Title
        """
        self.cursor.execute(query, (genre_name,))
        return self.cursor.fetchall()

    # get or create watchlist for user
    def get_watchlist(self, user_id):
        self.cursor.execute("select WatchlistID from Watchlist where UserID=%s", (user_id,))
        result = self.cursor.fetchone()
        if result:
            return result[0]
        # if watchlist does not exist, create it
        self.cursor.execute("insert into Watchlist (UserID) values (%s)", (user_id,))
        self.conn.commit()
        return self.cursor.lastrowid

    # search by title
    def search_show_by_title(self, query):
        like = f"%{query}%"
        self.cursor.execute("""
            SELECT ShowID, Title, ReleaseYear, EpCount, AverageRating, Description
            FROM Shows
            WHERE Title LIKE %s
        """, (like,))
        return self.cursor.fetchall()

    # add show to user's watchlist
    def add_show_to_watchlist(self, user_id, title):
        title = title.strip()
        self.cursor.execute("select ShowID from Shows where lower(Title)=lower(%s)", (title,))
        row = self.cursor.fetchone()
        if not row:
            print("show not found")
            return
        show_id = row[0]

        watchlist_id = self.get_watchlist(user_id)

        # check if show already in watchlist
        self.cursor.execute("select * from WatchlistShows where WatchlistID=%s and ShowID=%s", (watchlist_id, show_id))
        if self.cursor.fetchone():
            print("already in watchlist")
            return

        # insert show with default status
        self.cursor.execute("insert into WatchlistShows (WatchlistID, ShowID, Status) values (%s, %s, 'Plan to Watch')", (watchlist_id, show_id))
        self.conn.commit()
        print("added to watchlist")

    # remove show from user's watchlist
    def remove_show_from_watchlist(self, user_id, title):
        title = title.strip()
        self.cursor.execute("select ShowID from Shows where lower(Title)=lower(%s)", (title,))
        row = self.cursor.fetchone()
        if not row:
            print("show not found")
            return
        show_id = row[0]

        watchlist_id = self.get_watchlist(user_id)

        # check if show exists in watchlist
        self.cursor.execute("select * from WatchlistShows where WatchlistID=%s and ShowID=%s", (watchlist_id, show_id))
        if not self.cursor.fetchone():
            print("not in watchlist")
            return

        # delete show from watchlist
        self.cursor.execute("delete from WatchlistShows where WatchlistID=%s and ShowID=%s", (watchlist_id, show_id))
        self.conn.commit()
        print("removed from watchlist")

    # print user's watchlist with status and rating
    def view_watchlist(self, user_id):
        watchlist_id = self.get_watchlist(user_id)
        self.cursor.execute("""
            select s.ShowID, s.Title, s.ReleaseYear, s.EpCount, ws.Status, s.AverageRating
            from WatchlistShows ws
            join Shows s on ws.ShowID = s.ShowID
            where ws.WatchlistID=%s
            order by s.Title
        """, (watchlist_id,))
        shows = self.cursor.fetchall()
        if not shows:
            print("watchlist is empty")
            return

        print("\n--- your watchlist ---")
        for sid, title, year, eps, status, avg in shows:
            genres = self.get_genres_for_show(sid)  # get genres for display
            rating = f"{round(avg,1)}" if avg else ""  # format average rating
            print(f"{title} ({year}) - {eps} eps - [{status}] {rating}")
            print(f"   genres: {genres}")

    #watchlist details 
    def get_watchlist_details(self, user_id):
        """Return list of dicts for all shows in user's watchlist"""
        watchlist_id = self.get_watchlist(user_id)
        self.cursor.execute("""
            SELECT s.ShowID, s.Title, s.ReleaseYear, s.EpCount, ws.Status, s.AverageRating
            FROM WatchlistShows ws
            JOIN Shows s ON ws.ShowID = s.ShowID
            WHERE ws.WatchlistID=%s
            ORDER BY s.Title
        """, (watchlist_id,))
        shows = self.cursor.fetchall()
        result = []
        for sid, title, year, eps, status, avg in shows:
            genres = self.get_genres_for_show(sid)
            result.append({
                "ShowID": sid,
                "Title": title,
                "Year": year,
                "Eps": eps,
                "Status": status,
                "Rating": round(avg,1) if avg else None,
                "Genres": genres
            })
        return result
    
    def rate_show_frontend(self, user_id, title, rating):
        self.cursor.execute(
            "SELECT ShowID FROM Shows WHERE LOWER(Title)=LOWER(%s)", (title.strip(),)
        )
        row = self.cursor.fetchone()
        if not row:
            return False
        show_id = row[0]
        self.cursor.execute("""
            INSERT INTO Ratings (UserID, ShowID, RatingValue)
            VALUES (%s, %s, %s)
            ON DUPLICATE KEY UPDATE RatingValue=VALUES(RatingValue)
        """, (user_id, show_id, rating))
        self.conn.commit()
        # update average rating after rating
        self.update_show_average_rating(show_id)
        return True

    # avg + update shows
    def update_show_average_rating(self, show_id):
        # get average rating from Ratings table
        self.cursor.execute("""
            SELECT AVG(RatingValue)
            FROM Ratings
            WHERE ShowID=%s
        """, (show_id,))
        avg = self.cursor.fetchone()[0]

        # update Shows table
        self.cursor.execute("""
            UPDATE Shows
            SET AverageRating=%s
            WHERE ShowID=%s
        """, (avg, show_id))
        self.conn.commit()

    #show status
    def change_show_status_frontend(self, user_id, title, new_status):
        # get show id by title
        self.cursor.execute(
            "SELECT ShowID FROM Shows WHERE LOWER(Title)=LOWER(%s)", (title.strip(),)
        )
        row = self.cursor.fetchone()
        if not row:
            return False  # show not found

        show_id = row[0]
        # get user's watchlist id
        watchlist_id = self.get_watchlist(user_id)

        # update status
        self.cursor.execute(
            "UPDATE WatchlistShows SET Status=%s WHERE WatchlistID=%s AND ShowID=%s",
            (new_status, watchlist_id, show_id)
        )
        self.conn.commit()
        return True

    def get_show(self, show_id):
        self.cursor.execute(
            "select ShowID, Title, ReleaseYear, EpCount, AverageRating, Description from Shows where ShowID=%s",
            (show_id,)
        )
        return self.cursor.fetchone()

    def get_user_rating(self, user_id, show_id):
        self.cursor.execute(
            "select RatingValue from Ratings where UserID=%s and ShowID=%s", (user_id, show_id)
        )
        row = self.cursor.fetchone()
        return float(row[0]) if row and row[0] is not None else None

    def get_username(self, user_id):
        self.cursor.execute("select Username from Users where UserID=%s", (user_id,))
        row = self.cursor.fetchone()
        return row[0] if row else "User"

    def get_user_ratings(self, user_id):
        self.cursor.execute("""
            select s.Title, r.RatingValue
            from Ratings r
            join Shows s on s.ShowID = r.ShowID
            where r.UserID=%s
            order by s.Title
        """, (user_id,))
        return self.cursor.fetchall()