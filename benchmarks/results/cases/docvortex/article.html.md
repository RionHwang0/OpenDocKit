<a id="html-af2ac79a49cce4bbf2a7"></a>
# Deploying with blue-green releases

A blue-green release keeps two identical environments. Traffic moves from *blue* to *green* in one switch, and moves back just as quickly if something is wrong.

<a id="html-9542320d1c7f25087b48"></a>
## Checklist

1. Deploy the new version to green.
2. Run smoke tests against green.
    - Login
    - Checkout
3. Switch the load balancer.

<a id="html-3b2672acbcc6d96ae1d2"></a>
## Cost and risk

<table> <tr><th rowspan="2">Strategy</th><th colspan="2">Cost</th><th rowspan="2">Rollback time</th></tr> <tr><th>Compute</th><th>Operations</th></tr> <tr><td>Blue-green</td><td>2×</td><td>Low</td><td>Seconds</td></tr> <tr><td>Rolling</td><td>1.1×</td><td>Medium</td><td>Minutes</td></tr> </table>

<a id="html-161cc3041bc9df1288c2"></a>
## Switch command

```batch
lb set-backend --pool green --drain 30s
lb status --wait healthy
```

Expected error budget burn during a switch is $\frac{t\cdot e}{T}$, where *t* is the switch time.