#pragma once
#include <string>
// Exact script text from official OpenViking
// b8e88959f3ab437b4d08514eceaa7221cca470dc.
inline std::string expected_script_source(const std::string &name) {
  if (name == "ragfs.cache.query.begin_fill.v1")
    return R"OVSCRIPT(
local epoch = redis.call("HGET", KEYS[1], "__epoch")
local created = 0
local now_ms = tonumber(ARGV[5])
local score
if not epoch then
    epoch = ARGV[2]
    created = 1
    redis.call("HSET", KEYS[1], "__epoch", epoch)
end
local value = redis.call("HGET", KEYS[1], ARGV[1])
local ttl = tonumber(ARGV[3])
if ttl > 0 then
    redis.call("PEXPIRE", KEYS[1], ttl)
    score = now_ms + ttl
elseif created == 1 then
    redis.call("PEXPIRE", KEYS[1], ARGV[4])
    score = now_ms + tonumber(ARGV[4])
else
    local pttl = redis.call("PTTL", KEYS[1])
    if pttl >= 0 then score = now_ms + pttl
    else score = tonumber(ARGV[6]) end
end
redis.call("ZADD", KEYS[2], score, KEYS[1])
if value then return { epoch, 1, value } end
return { epoch, 0 }
)OVSCRIPT";
  if (name == "ragfs.cache.query.fill_if_epoch.v1")
    return R"OVSCRIPT(
if redis.call("HGET", KEYS[1], "__epoch") ~= ARGV[1] then return 0 end
redis.call("HSET", KEYS[1], ARGV[2], ARGV[3])
local ttl = tonumber(ARGV[4])
local score
if ttl > 0 then
    redis.call("PEXPIRE", KEYS[1], ttl)
    score = tonumber(ARGV[5]) + ttl
else
    redis.call("PERSIST", KEYS[1])
    score = tonumber(ARGV[6])
end
redis.call("ZADD", KEYS[2], score, KEYS[1])
return 1
)OVSCRIPT";
  if (name == "ragfs.cache.query.delete_bucket.v1")
    return R"OVSCRIPT(
if #ARGV > 0 then
    if ARGV[1] ~= "cleanup_expired" then
        return redis.error_reply("unsupported delete bucket mode")
    end
    local members = redis.call("ZRANGEBYSCORE", KEYS[1], ARGV[2], ARGV[3], "LIMIT", 0, ARGV[4])
    if #members == 0 then return 0 end
    local expired = {}
    for _, member in ipairs(members) do
        if redis.call("EXISTS", member) == 0 then
            expired[#expired + 1] = member
        end
    end
    if #expired == 0 then return 0 end
    return redis.call("ZREM", KEYS[1], unpack(expired))
end
redis.call("UNLINK", KEYS[1])
redis.call("ZREM", KEYS[2], KEYS[1])
return 1
)OVSCRIPT";
  return std::string();
}
