function [b_syn, parts] = modify_brir_rt_GATE6_RTCORR(b, fs, mixing_time, schroeder_f, ...
                                               factor, out_len, binNoise, env_comp, ...
                                               mp_cache, synth_unity, n_overlap, ...
                                               tail_cache)
%MODIFY_BRIR_RT_GATE6_RTCORR  Broadband BRIR synthesis with reverberation time
% scaling.
%
% The measured BRIR is split at schroeder_f. Below the split the decay is
% represented by a modal model estimated with ESPRIT and re-synthesized with
% scaled damping. Above the split the measured octave band decay curves shape
% binaural noise. The two bands are then recombined with the measured early
% part of the response.
%
% ARGUMENTS
%   b, fs, mixing_time, schroeder_f, factor, out_len and binNoise are as in
%   modify_brir_rt_RTCORR.
%
%   env_comp     modal amplitude convention:
%                  false  real_amp = hypot(c,s)
%                  true   real_amp = hypot(c,s) .* exp(alpha_base), the onset
%                         compensation for the n = 0 envelope sample
%   mp_cache     modal model to reuse. With a cache supplied the estimator
%                branch is not taken, so every condition of one BRIR shares
%                one model.
%   synth_unity  false, factor 1.0 returns the measurement unchanged. true,
%                factor 1.0 runs the full chain with alpha_rt = alpha_base,
%                which reconstructs the room at its own reverberation time.
%   n_overlap    crossfade length at the join, default 128, zero for a plain
%                concatenation.
%   tail_cache   high band late tail to use instead of synthesizing one.
%
% CONDITION SPECIFIC CONVERSION
%   alpha_rt   = alpha_base ./ factor
%   phi_prod   = atan2(-s, c)
%   init_phase = -phi_prod
%   real modes : real_amp = |c|, phi_prod = 0 for c >= 0 and pi otherwise
%
% The envelope compensation is one scalar per mode and corrects the onset
% only. After the mixing time the damping transitions to alpha_rt through a
% raised cosine ramp, which a single scalar does not fully correct. Both
% exp(alpha_base) and exp(alpha_rt) are returned in parts so the residual can
% be measured.
%
% OUTPUTS
%   b_syn  [out_len x 2] broadband stereo BRIR
%   parts  .b_early_high, .high_late_syn, .b_low_mod, .mp, .env_factor_rt,
%          .env_factor_base, .alpha_rt, .real_amp, .init_phase

    if nargin < 6  || isempty(out_len);     out_len     = 96000; end
    if nargin < 8  || isempty(env_comp);    env_comp    = false; end
    if nargin < 9;                          mp_cache    = [];    end
    if nargin < 10 || isempty(synth_unity); synth_unity = false; end
    if nargin < 11 || isempty(n_overlap);   n_overlap   = 128;   end
    if nargin < 12;                         tail_cache  = [];    end
    validateattributes(synth_unity, {'logical','numeric'}, {'scalar','binary'}, ...
                       mfilename, 'synth_unity', 10);
    validateattributes(n_overlap, {'numeric'}, ...
                       {'scalar','integer','nonnegative','even'}, ...
                       mfilename, 'n_overlap', 11);
    synth_unity = logical(synth_unity);
    b = double(b);

    %% prepare: trim pre-delay relative to the direct sound
    ds = find_direct_path(b, fs);
    ds = round(mean(ds));
    b  = b(max(ds-100, 1):end, :);

    % Measured bypass, guarded by synth_unity so a synthesized unity condition
    % is always an explicit request rather than a consequence of factor.
    if abs(factor - 1) < 1e-12 && ~synth_unity
        b_syn = zeros(out_len, 2);
        L = min(size(b, 1), out_len);
        b_syn(1:L, :) = b(1:L, :);
        parts = struct('bypass', true, 'b_early_high', [], 'high_late_syn', [], ...
                       'b_low_mod', [], 'mp', {mp_cache}, 'env_factor_rt', [], ...
                       'env_factor_base', [], 'alpha_rt', [], 'real_amp', [], ...
                       'init_phase', []);
        return;
    end

    %% filterbank (1/6 oct, 50..24000 Hz)
    nOct = 6; f_low = 50; f_high = 24000;
    [G, ~, ~, fh] = nOctFilt_filters(b, fs, nOct, f_low, f_high);

    %% low frequency part: modal synthesis with reverberation time scaling
    f_low_start = 2;                       % neglect the first band
    f_low_end   = find(fh > schroeder_f, 1);
    G_low = sum(G(:, f_low_start:f_low_end), 2);

    b_freq     = fft(b, length(G_low));
    b_low_freq = b_freq .* [G_low G_low];
    b_low      = ifft(b_low_freq, [], 1);
    b_low      = b_low(1:length(b), :);

    ds_f = 96;                             % downsample factor, ~500 Hz analysis rate
    if isempty(mp_cache)
        % Upper edge of the modelled band. This is the analysis Nyquist rather
        % than the band edge, so only a pole sitting on the Nyquist itself is
        % rejected and valid conjugate pairs slightly above the band edge are
        % kept.
        f_model_max = (fs/ds_f)/2 * (1 - 1e-9);
        mp = cell(1,2);
        mp{1} = extract_modal_parameters_RTCORR(b_low(:,1), fs/ds_f, fs, ds_f, f_model_max);
        mp{2} = extract_modal_parameters_RTCORR(b_low(:,2), fs/ds_f, fs, ds_f, f_model_max);
    else
        mp = mp_cache;
    end

    t_switch = mixing_time;                % [s]
    len      = length(b_low) / fs;         % [s]
    mod_len  = len * max(factor, 1);       % allow a longer buffer when RT grows

    cv = cell(1,2);
    for ch = 1:2
        cv{ch} = convert_gate5b_rtcorr(mp{ch}, factor, env_comp);
    end

    b_low_mod_rs      = create_eds_signal_tv(mod_len, mp{1}.f_prod, cv{1}.real_amp, ...
                              mp{1}.alpha_base, cv{1}.alpha_rt, -cv{1}.init_phase, ...
                              fs/ds_f, t_switch, 10);
    b_low_mod_rs(:,2) = create_eds_signal_tv(mod_len, mp{2}.f_prod, cv{2}.real_amp, ...
                              mp{2}.alpha_base, cv{2}.alpha_rt, -cv{2}.init_phase, ...
                              fs/ds_f, t_switch, 10);
    b_low_mod = resample(b_low_mod_rs, ds_f, 1);

    %% high frequency part: decay shaped binaural noise
    % One shared tail. Schneiderwind et al. 2026 Sec. 3.1: "For each of the two
    % rooms, one binaural late reverb tail was considered per scaling as the
    % late reverberant field was assumed not to significantly change along the
    % considered area and be perceptually direction-independent after the
    % mixing time. This also significantly decreases the time required for
    % processing the data sets."
    %
    % tail_cache carries that tail. It is empty by default because this
    % function only ever sees one BRIR, so sharing is the caller's decision. A
    % cached tail is valid only for the same factor, since the decay curves are
    % resampled by it, and for the same out_len.
    if ~isempty(tail_cache)
        validateattributes(tail_cache, {'numeric'}, {'2d','ncols',2,'finite'}, ...
                           mfilename, 'tail_cache', 12);
        high_late_syn = tail_cache;
    else
    [Gn, ~, ~, ~] = nOctFilt_filters(zeros(2*fs, 1), fs, nOct, f_low, f_high);

    binNoiseBands = zeros(2*fs, 2, size(G,2)-1-f_low_end);
    for band = (f_low_end + 1) : size(G,2) - 1
        bnn = ifft(fft(binNoise(1001:1000+(2*fs), :), length(Gn)) .* [Gn(:,band) Gn(:,band)], [], 1);
        binNoiseBands(:,:,band-f_low_end) = bnn(1:2*fs, :);
    end

    energy = @(x) sum(x.^2);
    b_late_high_energy      = zeros(size(G,2)-1-f_low_end, 2);
    b_late_high_decay_curve = cell(1, size(G,2)-1-f_low_end);
    for band = (f_low_end + 1) : size(G,2) - 1
        b_band = ifft(b_freq .* [G(:,band) G(:,band)], [], 1);
        b_band = b_band(1:length(b), :);
        ldb_l  = lundeby(b_band(:,1), fs);
        ldb_r  = lundeby(b_band(:,2), fs);
        ldb    = round(mean([ldb_l ldb_r]));
        b_late_high = b_band(100+round(mixing_time*fs) : ldb, :);
        b_late_high_energy(band-f_low_end, :)      = energy(b_late_high);
        b_late_high_decay_curve{band-f_low_end}    = schroeder_FIXED(b_late_high);
    end

    high_late_syn = zeros(out_len, 2);
    for hh = 1:numel(b_late_high_decay_curve)
        dc = b_late_high_decay_curve{hh};              % [L x 2] decay curve in dB
        if factor ~= 1                                  % high band decay scaling
            Ls = max(round(size(dc,1) * factor), 2);
            dc = interp1((1:size(dc,1))', dc, linspace(1, size(dc,1), Ls)', 'linear');
        end
        L  = min(size(dc,1), 2*fs);                     % cannot exceed available noise
        nb = squeeze(binNoiseBands(1:L, :, hh)) .* db2mag(dc(1:L, :));
        esc = energy(nb) ./ b_late_high_energy(hh, :);
        Lc = min(L, out_len);
        high_late_syn(1:Lc, :) = high_late_syn(1:Lc, :) + nb(1:Lc, :) ./ sqrt(esc);
    end
    end   % tail_cache

    %% early high part (up to the mixing time) from the original
    g_hi = sum(G(:, f_low_end+1:end-1), 2);
    b_early_full = ifft(b_freq .* [g_hi g_hi], [], 1);
    E = 100 + round(mixing_time*fs);           % the join
    b_early_high = b_early_full(1:E, :);

    %% combine the low band with the early high band and the synthesized tail
    % A plain concatenation at the join can leave a single sample
    % discontinuity. n_overlap blends across it with an equal power cosine
    % centred on the join, n_overlap/2 either side, taking the fade out samples
    % from measured material that already exists past the mixing time. The tail
    % is brought forward by n_overlap/2 and continues from there, so there is
    % one blend region and no second seam.
    b_syn = zeros(out_len, 2);
    if n_overlap > 0
        assert(size(b_early_full,1) >= E + n_overlap/2, ...
               ['modify_brir_rt_GATE6_RTCORR:shortEarly, the measured band has ' ...
                'fewer than %d samples past the join, so the crossfade cannot ' ...
                'be centred.'], n_overlap/2);
        hi = splice_overlap_rtcorr(b_early_full(1:E+n_overlap/2, :), ...
                                   high_late_syn, n_overlap, E);
    else
        hi = [b_early_high; high_late_syn];
    end
    Lh = min(size(hi,1), out_len);
    b_syn(1:Lh, :) = hi(1:Lh, :);
    Ll = min(size(b_low_mod,1), out_len);
    b_syn(1:Ll, :) = b_syn(1:Ll, :) + b_low_mod(1:Ll, :);

    parts = struct('bypass', false, 'b_early_high', b_early_high, ...
        'high_late_syn', high_late_syn, 'b_low_mod', b_low_mod, 'mp', {mp}, ...
        'env_factor_rt',   {{exp(cv{1}.alpha_rt), exp(cv{2}.alpha_rt)}}, ...
        'env_factor_base', {{exp(mp{1}.alpha_base), exp(mp{2}.alpha_base)}}, ...
        'alpha_rt',   {{cv{1}.alpha_rt,   cv{2}.alpha_rt}}, ...
        'real_amp',   {{cv{1}.real_amp,   cv{2}.real_amp}}, ...
        'init_phase', {{cv{1}.init_phase, cv{2}.init_phase}});
end

%% splice helper
function hi = splice_overlap_rtcorr(b_early_ext, high_late_syn, n_ov, E)
%SPLICE_OVERLAP_RTCORR  Equal power cosine crossfade centred on sample E.
%
% b_early_ext holds E + n_ov/2 samples: the measured high band up to the join
% plus the n_ov/2 samples beyond it that the fade out needs.
%
% The tail starts at E - n_ov/2 + 1 and runs on from there without a break, so
% there is one blend region and the tail is never cut or duplicated. Squared
% cosine and sine sum to one, so total power is held constant through the
% window, where a linear fade would dip in the middle.
n_half  = n_ov/2;
w_start = E - n_half + 1;

t     = ((1:n_ov)' - 0.5) / n_ov;      % centres of the n_ov weight steps
w_out = cos(pi/2 * t);                 % 1 to 0
w_in  = sin(pi/2 * t);                 % 0 to 1
                                       % w_out.^2 + w_in.^2 == 1

Lt = size(high_late_syn, 1);
hi = zeros(max(E + n_half, w_start + Lt - 1), 2);

hi(1:E+n_half, :) = b_early_ext;
hi(w_start:E+n_half, :) = hi(w_start:E+n_half, :) .* [w_out w_out];

tail = high_late_syn;
tail(1:n_ov, :) = tail(1:n_ov, :) .* [w_in w_in];
idx = w_start : w_start + Lt - 1;
hi(idx, :) = hi(idx, :) + tail;
end

%% conversion helper
function c = convert_gate5b_rtcorr(model, factor, env_comp)
% Condition specific conversion from the neutral model to the production
% amplitude and phase. The only quantity that depends on env_comp is real_amp.
alpha_rt = model.alpha_base ./ factor;

cc = model.coef_c; ss = model.coef_s;
g  = hypot(cc, ss);
phi_prod = atan2(-ss, cc);

% real (DC) modes: single column, sign carried by phase 0 or pi
ir = model.is_real;
g(ir)        = abs(cc(ir));
phi_prod(ir) = pi * (cc(ir) < 0);

if env_comp
    % Onset compensation. create_eds_signal_tv builds env = exp(-cumsum(d_vec))
    % with d_vec(1) = alpha_base, so the n = 0 envelope value is
    % exp(-alpha_base) and exp(+alpha_base) is the exact onset compensation.
    % It is one scalar per mode and corrects the onset only, not the complete
    % time varying envelope after the damping transitions to alpha_rt.
    real_amp = g .* exp(model.alpha_base);
else
    real_amp = g;
end

c = struct('alpha_rt', alpha_rt, 'real_amp', real_amp, ...
           'init_phase', -phi_prod, 'phi_prod', phi_prod, 'g', g);
end
