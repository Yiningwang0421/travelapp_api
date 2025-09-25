from flask import Flask, request, jsonify, send_from_directory
import mysql.connector
from werkzeug.utils import secure_filename
import os
import uuid  # 用于生成唯一文件名
from dotenv import load_dotenv



load_dotenv()
app = Flask(__name__)


def convert_post_data(posts):
    """ 转换数据库查询的数据，使其可以被 JSON 编码 """
    for post in posts:
        post["latitude"] = float(post["latitude"])  # 转换 Decimal -> float
        post["longitude"] = float(post["longitude"])  # 转换 Decimal -> float
        post["created_at"] = post["created_at"].strftime("%a, %d %b %Y %H:%M:%S GMT")  #  转换 datetime -> string
    return posts


# 数据库连接
def get_db_connection():
    db_host = os.getenv("DB_HOST")
    db_user = os.getenv("DB_USER")
    db_pass = os.getenv("DB_PASS")
    db_name = os.getenv("DB_NAME")

    print(f"Connecting to MySQL at {db_host}")  #  调试信息

    return mysql.connector.connect(
        host=db_host,
        user=db_user,
        password=db_pass,
        database=db_name
    )
UPLOAD_FOLDER = "uploads"  # 你要存图片的文件夹
os.makedirs(UPLOAD_FOLDER, exist_ok=True)  # 如果文件夹不存在，就创建

@app.route("/upload-image", methods=["POST"])
def upload_image():
    if "file" not in request.files:
        return jsonify({"error": "No file part"}), 400

    file = request.files["file"]

    if file.filename == "":
        return jsonify({"error": "No selected file"}), 400

    #   生成唯一文件名**
    unique_filename = str(uuid.uuid4()) + os.path.splitext(file.filename)[1]

    #   保存文件**
    file_path = os.path.join(UPLOAD_FOLDER, unique_filename)
    file.save(file_path)

    #   生成访问 URL**
    file_url = f"https://api.vvhe.ca/uploads/{unique_filename}"

    return jsonify({"message": "File uploaded successfully!", "file_url": file_url})

@app.route("/uploads/<filename>")
def uploaded_file(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)



#  主页
@app.route("/")
def home():
    return jsonify({"message": "Welcome to the Travel App API!"})

#  数据库测试
@app.route("/db-check", methods=["GET"])
def db_check():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT 1")
        return jsonify({"status": "Database Connected!"})
    except Exception as e:
        return jsonify({"error": str(e)})

#  创建帖子
@app.route("/posts", methods=["POST"])
def create_post():
    try:
        data = request.json
        user_id = request.headers.get("User-ID")  # Get the creator's user ID from request header

        if not user_id:
            return jsonify({"error": "User-ID is required"}), 400  # Ensure a user ID is provided

        conn = get_db_connection()
        cursor = conn.cursor()

        query = """
        INSERT INTO posts (title, place_type, activity_type, audience_type, description, photo_url, latitude, longitude, creator_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
        values = (
            data["title"],
            data["place_type"],
            data["activity_type"],
            data["audience_type"],
            data["description"],
            data["photo_url"],
            data["latitude"],
            data["longitude"],
            user_id,  # Include creator_id
        )

        cursor.execute(query, values)
        conn.commit()
        return jsonify({"message": "Post created!", "post_id": cursor.lastrowid})
    except Exception as e:
        return jsonify({"error": str(e)})


#  获取帖子（支持分页、筛选）
@app.route("/posts", methods=["GET"])
def get_posts():
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 获取查询参数
        page = int(request.args.get("page", 1))
        limit = int(request.args.get("limit",50))
        offset = (page - 1) * limit

        # 可选筛选条件
        place_type = request.args.get("place_type")
        activity_type = request.args.get("activity_type")
        audience_type = request.args.get("audience_type")
        creator_id = request.args.get("creator_id")

        # 构造 SQL 语句
        query = "SELECT * FROM posts WHERE 1=1"
        values = []

        if creator_id:
            query += " AND creator_id = %s"
            values.append(creator_id)
        if place_type:
            query += " AND place_type = %s"
            values.append(place_type)
        if activity_type:
            query += " AND activity_type = %s"
            values.append(activity_type)
        if audience_type:
            query += " AND audience_type = %s"
            values.append(audience_type)

        query += " LIMIT %s OFFSET %s"
        values.extend([limit, offset])

        cursor.execute(query, values)
        posts = cursor.fetchall()
        return jsonify(posts)
    except Exception as e:
        print("❌ Error:", str(e))  # 🛑 如果有错误，打印错误信息
        return jsonify({"error": str(e)}), 500

#  获取单个帖子
@app.route("/posts/<int:post_id>", methods=["GET"])
def get_post(post_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        query = "SELECT * FROM posts WHERE id = %s"
        cursor.execute(query, (post_id,))
        post = cursor.fetchone()

        if not post:
            return jsonify({"error": "Post not found"}), 404

        return jsonify(post)
    except Exception as e:
        return jsonify({"error": str(e)})

#  更新帖子
@app.route("/posts/<int:post_id>", methods=["PUT"])
def update_post(post_id):
    try:
        data = request.json
        user_id = request.headers.get("User-ID")  # Get user ID from request header

        if not user_id:
            return jsonify({"error": "User-ID is required"}), 400

        conn = get_db_connection()
        cursor = conn.cursor()

        # Check if the post exists and if the user is the creator
        cursor.execute("SELECT creator_id FROM posts WHERE id = %s", (post_id,))
        post = cursor.fetchone()

        if not post:
            return jsonify({"error": "Post not found"}), 404
        
        if str(post[0]) != user_id:
            return jsonify({"error": "Unauthorized: You can only update your own posts"}), 403

        # Update the post
        query = """
        UPDATE posts
        SET title = %s, place_type = %s, activity_type = %s, audience_type = %s,
            description = %s, photo_url = %s, latitude = %s, longitude = %s
        WHERE id = %s
        """
        values = (
            data["title"],
            data["place_type"],
            data["activity_type"],
            data["audience_type"],
            data["description"],
            data["photo_url"],
            data["latitude"],
            data["longitude"],
            post_id,
        )

        cursor.execute(query, values)
        conn.commit()

        return jsonify({"message": "Post updated!"})
    except Exception as e:
        return jsonify({"error": str(e)})

#  删除帖子
@app.route("/posts/<int:post_id>", methods=["DELETE"])
def delete_post(post_id):
    try:
        user_id = request.headers.get("User-ID")  # Get user ID from request header

        if not user_id:
            return jsonify({"error": "User-ID is required"}), 400

        conn = get_db_connection()
        cursor = conn.cursor()

        # Check if the post exists and if the user is the creator
        cursor.execute("SELECT creator_id FROM posts WHERE id = %s", (post_id,))
        post = cursor.fetchone()

        if not post:
            return jsonify({"error": "Post not found"}), 404
        
        if str(post[0]) != user_id:
            return jsonify({"error": "Unauthorized: You can only delete your own posts"}), 403

        # Delete the post
        cursor.execute("DELETE FROM posts WHERE id = %s", (post_id,))
        conn.commit()

        return jsonify({"message": "Post deleted!"})
    except Exception as e:
        return jsonify({"error": str(e)})

#  点赞帖子
@app.route("/posts/<int:post_id>/like", methods=["POST"])
def like_post(post_id):
    try:
        user_id = request.headers.get("User-ID")
        conn = get_db_connection()
        cursor = conn.cursor()

        # 检查用户是否已点赞
        cursor.execute("SELECT * FROM user_likes WHERE user_id = %s AND post_id = %s", (user_id, post_id))
        if cursor.fetchone():
            return jsonify({"message": "Already liked"}), 400

        # 添加点赞记录
        cursor.execute("INSERT INTO user_likes (user_id, post_id) VALUES (%s, %s)", (user_id, post_id))
        conn.commit()

        # 更新帖子点赞数量
        cursor.execute("UPDATE posts SET likes_count = likes_count + 1 WHERE id = %s", (post_id,))
        conn.commit()

        return jsonify({"message": "Post liked!"})
    except Exception as e:
        return jsonify({"error": str(e)})

#  取消点赞帖子
@app.route("/posts/<int:post_id>/like", methods=["DELETE"])
def unlike_post(post_id):
    try:
        user_id = request.headers.get("User-ID")
        conn = get_db_connection()
        cursor = conn.cursor()

        # 检查用户是否已点赞
        cursor.execute("SELECT * FROM user_likes WHERE user_id = %s AND post_id = %s", (user_id, post_id))
        if not cursor.fetchone():
            return jsonify({"message": "Not liked yet"}), 400

        # 删除点赞记录
        cursor.execute("DELETE FROM user_likes WHERE user_id = %s AND post_id = %s", (user_id, post_id))
        conn.commit()

        # 更新帖子点赞数量
        cursor.execute("UPDATE posts SET likes_count = likes_count - 1 WHERE id = %s AND likes_count > 0", (post_id,))
        conn.commit()

        return jsonify({"message": "Post unliked!"})
    except Exception as e:
        return jsonify({"error": str(e)})

#  收藏帖子
@app.route("/posts/<int:post_id>/favorite", methods=["POST"])
def favorite_post(post_id):
    try:
        user_id = request.headers.get("User-ID")
        conn = get_db_connection()
        cursor = conn.cursor()

        # 检查用户是否已收藏
        cursor.execute("SELECT * FROM user_favorites WHERE user_id = %s AND post_id = %s", (user_id, post_id))
        if cursor.fetchone():
            return jsonify({"message": "Already favorited"}), 400

        # 添加收藏记录
        cursor.execute("INSERT INTO user_favorites (user_id, post_id) VALUES (%s, %s)", (user_id, post_id))
        conn.commit()

        return jsonify({"message": "Post favorited!"})
    except Exception as e:
        return jsonify({"error": str(e)})

#  取消收藏帖子
@app.route("/posts/<int:post_id>/favorite", methods=["DELETE"])
def unfavorite_post(post_id):
    try:
        user_id = request.headers.get("User-ID")
        conn = get_db_connection()
        cursor = conn.cursor()

        # 检查用户是否已收藏
        cursor.execute("SELECT * FROM user_favorites WHERE user_id = %s AND post_id = %s", (user_id, post_id))
        if not cursor.fetchone():
            return jsonify({"message": "Not favorited yet"}), 400

        # 删除收藏记录
        cursor.execute("DELETE FROM user_favorites WHERE user_id = %s AND post_id = %s", (user_id, post_id))
        conn.commit()

        return jsonify({"message": "Post unfavorited!"})
    except Exception as e:
        return jsonify({"error": str(e)})

#  获取用户点赞的帖子（按时间排序）
@app.route("/users/<user_id>/likes", methods=["GET"])
def get_user_likes(user_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        query = """
        SELECT posts.* FROM posts
        JOIN user_likes ON posts.id = user_likes.post_id
        WHERE user_likes.user_id = %s
        ORDER BY user_likes.created_at DESC
        """
        cursor.execute(query, (user_id,))
        likes = cursor.fetchall()

        return jsonify(likes)
    except Exception as e:
        return jsonify({"error": str(e)})

#  获取用户收藏的帖子（按时间排序）
@app.route("/users/<user_id>/favorites", methods=["GET"])
def get_user_favorites(user_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        query = """
        SELECT posts.* FROM posts
        JOIN user_favorites ON posts.id = user_favorites.post_id
        WHERE user_favorites.user_id = %s
        ORDER BY user_favorites.created_at DESC
        """
        cursor.execute(query, (user_id,))
        favorites = cursor.fetchall()

        return jsonify(favorites)
    except Exception as e:
        return jsonify({"error": str(e)})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=3000, debug=True,  ssl_context='adhoc')


