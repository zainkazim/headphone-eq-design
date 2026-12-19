function [b_syn, parts] = modify_brir_rt_RTCORR(b, fs, mixing_time, schroeder_f, ...
                                                factor, out_len, binNoise, mp_cache, ...
                                                synth_unity, n_overlap, tail_cache)
%MODIFY_BRIR_RT_RTCORR  Re-synthesize a BRIR's late reverberation and scale its
% reverberation time.
%
%   [b_syn, parts] = modify_brir_rt_RTCORR(b, fs, mixing_time, schroeder_f, ...
%                                          factor, out_len, binNoise, mp_cache, ...
%                                          synth_unity, n_overlap, tail_cache)
%
%   b            [N x 2] measured BRIR
%   fs           sampling rate in Hz
%   mixing_time  early/late boundary in s, nominally 0.05
%   schroeder_f  low/high split in Hz, nominally 180
%   factor       reverberation time multiplier
%   out_len      output length in samples, nominally 96000
%   binNoise     [samples x 2] binaural white noise asset
%   mp_cache     optional modal model from a previous call on the same BRIR.
%                Passing it across a condition loop makes every condition of
%                one position share one model, so the only thing varying
%                between conditions is factor.
%   synth_unity  optional, default false. Selects what factor 1.0 means:
%                  false  the measurement is returned unchanged
%                  true   the measurement runs through the full chain with no
%                         decay modification, giving a reconstruction of the
%                         room at its own reverberation time
%                The choice is explicit and is never inferred from factor, so
%                a measured reference and a synthesized unity condition can
%                coexist in one condition set.
%   n_overlap    optional, default 128. Crossfade length at the join between
%                the measured early part and the synthesized tail. Zero gives
%                a plain concatenation.
%   tail_cache   optional [N x 2] high band late tail to use instead of
%                synthesizing one. Valid only for its own factor and out_len.
%
%   b_syn        [out_len x 2]
%   parts        .mp is the model to cache, .bypass is true when the
%                measurement was returned unchanged
%
%   Below schroeder_f the decay is represented by a modal model. Above it the
%   measured decay curves shape binaural noise. The synthesis itself is in
%   modify_brir_rt_GATE6_RTCORR; this wrapper fixes the modal amplitude
%   convention and checks the output buffer.

    if nargin < 6 || isempty(out_len);      out_len     = 96000; end
    if nargin < 8;                          mp_cache    = [];    end
    if nargin < 9  || isempty(synth_unity); synth_unity = false; end
    if nargin < 10 || isempty(n_overlap);   n_overlap   = 128;   end
    if nargin < 11;                         tail_cache  = [];    end

    [b_syn, parts] = modify_brir_rt_GATE6_RTCORR(b, fs, mixing_time, schroeder_f, ...
                                                 factor, out_len, binNoise, true, ...
                                                 mp_cache, synth_unity, n_overlap, ...
                                                 tail_cache);

    % The tail is truncated to out_len silently, so a longer BRIR or a larger
    % factor would ship a cut reverberation. Fail instead.
    last_nz = find(any(abs(b_syn) > 0, 2), 1, 'last');
    if ~isempty(last_nz) && last_nz >= out_len
        error('modify_brir_rt_RTCORR:bufferOverrun', ...
              ['Tail still active at the last output sample (factor %.2f, ' ...
               'out_len %d = %.4f s). Reverberation TRUNCATED; increase ' ...
               'out_len and rebuild.'], factor, out_len, out_len/fs);
    end
end
