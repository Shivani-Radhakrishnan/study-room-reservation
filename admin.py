from flask import Flask, jsonify, render_template
from flask import (Blueprint, abort, flash, redirect, render_template,
                   request, session, url_for)

bp = Blueprint("admin", __name__, url_prefix="/admin")
@bp.route("/check-rooms", methods=["GET"])
def check_rooms():
    return 
