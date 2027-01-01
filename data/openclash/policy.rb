# frozen_string_literal: true
require 'yaml'

module Policy
  PLAY = 'AND,((GEOSITE,google-play),(GEOIP,CN)),DIRECT'
  ZT = 'AND,((NETWORK,UDP),(DST-PORT,9993)),DIRECT'
  CN = /\A(GEOIP,cn,[^,]*全球直连)(,no-resolve)?\z/i

  def self.insert_before(rules, item, anchor)
    rules.delete(item)
    pos = rules.index { |line| line.start_with?("RULE-SET,#{anchor},") }
    raise 'missing anchor' unless pos
    rules.insert(pos, item)
  end

  def self.apply(v, ua, mode, blocked = [])
    raise 'bad config' unless v.is_a?(Hash)
    %w[proxy-providers rule-providers].each do |section|
      v.fetch(section, {}).each_value do |provider|
        next unless provider['type'] == 'http'
        if ENV['BUILDER_UA'] != '0'
          header = provider['header'] ||= {}
          header['User-Agent'] = [ua] unless header.keys.any? { |k| k.casecmp?('User-Agent') }
        end
        # Explicit opt-in only: a single TLS error or timeout is not proof of blocking.
        host = provider['url'].to_s[%r{\Ahttps://([A-Za-z0-9.-]+)(?=[:/]|$)}, 1]
        if host && blocked.include?(host.downcase) && provider['proxy'] == 'DIRECT'
          provider.delete('proxy')
        end
      end
    end
    rules = v['rules']
    return v if mode == 'provider'
    if rules.is_a?(Array)
      { 'Custom_Proxy_Domain' => [PLAY, 'BUILDER_PLAY'],
        'Custom_Port_Direct' => [ZT, 'BUILDER_ZT'] }.each do |anchor, (item, flag)|
        next unless ENV[flag] == '1' && rules.any? { |r| r.start_with?("RULE-SET,#{anchor},") }
        insert_before(rules, item, anchor)
      end
      rules.map! { |s| s.sub(CN, '\1') } if ENV['BUILDER_CN'] == '1'
    end
    address = ENV['BUILDER_DNS'].to_s
    return v unless address.match?(/\A127\.0\.0\.1:\d{1,5}\z/) && address.split(':').last.to_i.between?(1, 65535)
    return v unless v['dns'].is_a?(Hash) && v['dns']['enable'] != false
    return v if v['dns']['listen'].to_s.split(':').last == address.split(':').last
    groups = v.fetch('proxy-groups', [])
    group = groups.find { |g| g['name'].end_with?(' 手动选择') }
    return v unless group
    by_name = groups.to_h { |g| [g.fetch('name'), g] }
    pending = [group['name']]
    visited = {}
    until pending.empty?
      name = pending.pop
      return v if name == 'DIRECT'
      next if visited[name] || !by_name.key?(name)
      visited[name] = true
      pending.concat(Array(by_name[name]['proxies']))
    end
    dns = v.fetch('dns')
    local = [address]
    dns['nameserver'] = %w[8.8.8.8 1.1.1.1].map { |ip| "https://#{ip}/dns-query##{group['name']}" }
    %w[default-nameserver proxy-server-nameserver direct-nameserver].each { |k| dns[k] = local.dup }
    dns['direct-nameserver-follow-policy'] = false
    policy = dns['nameserver-policy'] ||= {}
    policy['geosite:cn,private'] = local.dup
    policy['rule-set:oc-cn-domain'] = local.dup if v.fetch('rule-providers', {}).key?('oc-cn-domain')
    # Optional per-router bootstrap domains. Do not ship private subscription URLs.
    ENV.fetch('BUILDER_BOOTSTRAP', '').split.each do |domain|
      raise 'invalid bootstrap name' unless domain.match?(/\A[a-z0-9.-]+\z/i)
      policy[domain] = local.dup
    end
    v
  end
end

if $PROGRAM_NAME == __FILE__
  path, ua, mode = ARGV
  tmp = "#{path}.builder.#{$$}"
  created = false
  begin
    raise if File.symlink?(path)
    File.open("#{path}.builder.lock", File::RDWR | File::CREAT, 0600) do |lock|
      lock.flock(File::LOCK_EX)
      src = File.read(path, encoding: 'UTF-8')
      v = YAML.safe_load(src, aliases: true)
      before = YAML.dump(v)
      blocked = ENV.fetch('BUILDER_PROVIDER_RETRY', '').downcase.split
      output = YAML.dump(Policy.apply(v, ua, mode, blocked))
      next if output == before
      File.open(tmp, File::WRONLY | File::CREAT | File::EXCL, 0600) do |file|
        created = true
        file.write(output)
      end
      YAML.safe_load(File.read(tmp), aliases: true)
      raise if File.read(path) != src
      File.rename(tmp, path)
    end
  rescue StandardError => e
    warn "OpenClash policy failure (#{e.class})"
    exit 1
  ensure
    File.unlink(tmp) if created && File.exist?(tmp)
  end
end
