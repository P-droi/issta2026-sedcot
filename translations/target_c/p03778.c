#include <stdio.h>

main()
{
    int a, b, w;

    scanf("%d %d %d", &w, &a, &b);

    if(b>a+w) printf("%d\n", b-a-w);

    else if(b<=a+w && b+w>=a) printf("%d\n", 0);

    else if(b+w<a) printf("%d\n", a-b-w);




}
