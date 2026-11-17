SELECT groupArray(user_id) AS users FROM (
  SELECT user_id, count() AS traces FROM events_core WHERE user_id != ''
  GROUP BY user_id ORDER BY traces DESC, user_id ASC LIMIT 5
)
