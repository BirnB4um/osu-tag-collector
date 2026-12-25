import sqlite3
import os
from pathlib import Path
import json
import time
import zlib
from Logger import get_logger


class DB:
    
    def __init__(self, data_folder:Path):
        
        self.logger = get_logger("Collector", str(data_folder/"log"))

        self.db_path = os.path.join(str(data_folder), "data.db")
                
        self.sql_connection = sqlite3.connect(self.db_path, check_same_thread=False, timeout=30)
        self.sql_cursor = self.sql_connection.cursor()
        
        self._init_sql()
        
        
        
    def _init_sql(self):
        if not (self.sql_connection and self.sql_cursor):
            self.logger.error("Error in init SQL: No SQL connection.")
            return

        self.sql_cursor.executescript(
            """
            CREATE TABLE IF NOT EXISTS beatmapsets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp INTEGER DEFAULT (strftime('%s', 'now')),
                data BLOB
            );
            """
        )

        self.sql_connection.commit()
        
        
    def add_data(self, data:dict):
        try:
            compressed_data = zlib.compress(json.dumps(data).encode("utf-8"), level=9)
            self.sql_cursor.execute(
                """
                INSERT INTO beatmapsets (data)
                VALUES (?)
                """, 
                (compressed_data,)
            )
            self.sql_connection.commit()
        except Exception as e:
            self.logger.error(f"Error while saving results to DB: {str(e)}", exc_info=True)
            self.sql_connection.rollback()


    def get_all_data(self):
        """
        iterate over all entires in the database.
        """
        
        try:
            self.sql_cursor.execute(
                """
                SELECT timestamp, data FROM beatmapsets
                ORDER BY id ASC
                """
            )
            while True:
                row = self.sql_cursor.fetchone()
                if not row:
                    break
                timestamp = row[0]
                compressed_data = row[1]
                decompressed_data = zlib.decompress(compressed_data).decode("utf-8")
                yield {"timestamp": timestamp, "data": json.loads(decompressed_data)}
                
        except Exception as e:
            self.logger.error(f"Error while fetching all beatmapsets from DB: {str(e)}", exc_info=True)
            