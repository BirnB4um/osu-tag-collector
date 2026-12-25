import os
import json
import sys
import time
import requests
import traceback
import signal
from pathlib import Path
from ossapi import Ossapi, RoomSearchMode, Scope, Grant, Room

from Logger import get_logger
from DB import DB


class TimeoutException(BaseException):
    # needs to be BaseException to not get caught in a try except block from the api
    pass

def timeout_handler(signum, frame):
    raise TimeoutException("The operation took too long and was forced to abort.")

signal.signal(signal.SIGALRM, timeout_handler)


def identity(type, value, **args):
    return value


class Collector:
    
    def __init__(self):
        
        self.collection_interval = 5 # seconds
        self.api_reconnect_interval = 60 * 60 * 10 # 10h
        self.last_api_connection_time = 0
        self.done = False
        
        self.data_folder = Path("/opt/osu_tag_collector/data")
        
        self.logger = get_logger("Collector", str(self.data_folder/"log"))
        
        self.db = DB(data_folder=self.data_folder)
        
        self.client_id = os.environ["CLIENT_ID"]
        self.client_secret = os.environ["CLIENT_SECRET"]
        
        self.connect_api()
        
        
        # load all target ids
        all_ids_file = self.data_folder / "all_ids.json"
        if not all_ids_file.is_file():
            raise RuntimeError("All IDs file not found. Put a file at data/all_ids.json containing a list of all beatmap IDs you want to collect.")
        
        with open(all_ids_file, "r") as f:
            self.all_ids = json.load(f)
        
        self.logger.info(f"Loaded {len(self.all_ids)} IDs to collect.")
        
        # save tag ids
        self.save_tag_ids()
        
        
        self.already_processed_ids = set()
        
        # load already processed ids
        self.logger.info("Loading already processed IDs from DB...")
        for entry in self.db.get_all_data():
            beatmapset = entry["data"]
            for bm in beatmapset["beatmaps"]:
                self.already_processed_ids.add(int(bm["id"]))
        
        
    
    def connect_api(self):
        self.logger.info("Connecting to API...")
        try:
            self.api = Ossapi(
                self.client_id, 
                self.client_secret
            )
            self.api._instantiate_type = identity
            self.last_api_connection_time = time.time()
        except Exception as e:
            self.logger.error(f"Error connecting to API: {e}", exc_info=True)
    
    
    def save_tag_ids(self):
        tag_data = self.api._request(None, "GET", "/tags")
        with open(self.data_folder / "tag_ids.json", "w") as f:
            json.dump(tag_data, f, indent=4)
    
    
    def fetch_next_id(self):
        while len(self.all_ids) > 0:
            next_id = self.all_ids.pop()
            if next_id in self.already_processed_ids:
                continue
            
            if len(self.all_ids) % 10000 == 0:
                self.logger.info(f"IDs: {len(self.all_ids)+1} remaining / {len(self.already_processed_ids)} processed.")
            
            return next_id

        self.logger.info("No more IDs to process.")
        self.done = True
        return None
    
    
    def get_beatmapset(self, map_id:int):
        
        signal.alarm(60)
        
        params = {"beatmap_id": map_id}
        data = self.api._request(None, "GET", "/beatmapsets/lookup", params=params)
        
        signal.alarm(0)
        return data
    
    
    def process_beatmapset(self, bm_set):
        
        # add ids to already processed
        for bm in bm_set["beatmaps"]:
            self.already_processed_ids.add(int(bm["id"]))
    
        # add to DB
        self.db.add_data(bm_set)
    
        
    def collect_tags(self):
        
        try:
            
            next_id = self.fetch_next_id()
            if next_id is None:
                return
            bm_set = self.get_beatmapset(next_id)
            
            self.process_beatmapset(bm_set)
            
        except requests.exceptions.ConnectionError as e:
            self.logger.error(f"Connection error occurred in API request: {e}", exc_info=True)
            self.connect_api()
        except Exception as e:
            self.logger.error(f"Error occurred in API request: {e}", exc_info=True)
        finally:
            signal.alarm(0)


    def run(self):
        self.logger.info("Starting Collector")
        
        while not self.done:
            try:
                
                # reconnect api check
                if (time.time() - self.last_api_connection_time) > self.api_reconnect_interval:
                    self.logger.info("Reconnecting to API. Triggered by interval.")
                    self.connect_api()
                    time.sleep(5)
                
                st = time.time()
                self.collect_tags()
                time.sleep(max(0, self.collection_interval - (time.time() - st)))
            except TimeoutException as e:
                self.logger.error("Timeout occured through signal.", exc_info=True)
                self.connect_api()
                time.sleep(5)
            except Exception as e:
                self.logger.error(f"Error in main loop: {e}", exc_info=True)
                time.sleep(60)
        
        self.logger.info("Collector stopped.")
            