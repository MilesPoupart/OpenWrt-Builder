#!/bin/sh
# Manual diagnostic. No provider edits, credentials or signed URLs in logs.
set -eu
if [ "$#" -eq 0 ]; then set -- /etc/openclash/config/*.yaml /etc/openclash/config/*.yml; fi
exec ruby -ryaml -e '
ARGV.each do |file|
  next unless File.file?(file)
  begin
    v = YAML.safe_load(File.read(file), aliases: true)
    %w[proxy-providers rule-providers].each do |section|
      v.fetch(section, {}).each_value do |p|
        next unless p["type"] == "http"
        url = p["url"].to_s
        next unless url.match?(%r{\Ahttps://[A-Za-z0-9.-]+(?::\d+)?(?:/[^\s"\\[:cntrl:]]*)?\z})
        host = url.split("/")[2]
        code = IO.popen(["curl","-q","-g","--noproxy","*","-s","-o","/dev/null","-w","%{http_code}","-m","10","-K","-"],"r+") do |io|
          io.puts "url = \"#{url}\""
          io.close_write
          io.read
        end
        puts "#{section} #{host} HTTP=#{code} curl=#{$?.exitstatus}"
      end
    end
  rescue StandardError => e
    warn "Provider diagnostic failed (#{e.class})"
  end
end
' -- "$@"
